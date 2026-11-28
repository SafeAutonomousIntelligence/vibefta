#define DOCTEST_CONFIG_IMPLEMENT_WITH_MAIN
#include <cmath>
#include <map>

#include "doctest.h"
#include "vibefta/expr.hpp"
#include "vibefta/io.hpp"

using namespace vibefta;

namespace {
double eval1(const std::string& src, double t = 1.0, const std::map<std::string, std::string>& params = {}) {
  expr::Program prog;
  expr::Compiler c(prog, [&](const std::string& n) -> const std::string* {
    auto it = params.find(n);
    return it == params.end() ? nullptr : &it->second;
  });
  uint32_t r = c.compile(src);
  std::vector<double> regs(prog.nregs, 0.0);
  regs[prog.time_reg] = t;
  prog.eval(regs.data(), 1, expr::Mode::Point, 0, 0);
  return regs[r];
}
}  // namespace

TEST_CASE("expressions: arithmetic and precedence") {
  CHECK(eval1("1 + 2 * 3") == 7);
  CHECK(eval1("2 ^ 3 ^ 2") == 512);  // right associative
  CHECK(eval1("-2 ^ 2") == -4);
  CHECK(eval1("(1 + 2) * 3") == 9);
  CHECK(eval1("min(3, 1, 2)") == 1);
  CHECK(eval1("2 * t", 5.0) == 10);
}

TEST_CASE("expressions: parameters, named arguments, defaults") {
  std::map<std::string, std::string> p = {{"lam", "1e-3"}, {"lam2", "2*lam"}, {"pump-a.rate", "5"}};
  CHECK(eval1("lam2", 1, p) == doctest::Approx(2e-3));
  CHECK(eval1("`pump-a.rate` * 2", 1, p) == 10);
  CHECK(eval1("pump-a.rate", 1, p) == 5);  // whole-string name with '-' and '.'
  CHECK(eval1("exponential(lam)", 1000, p) == doctest::Approx(1 - std::exp(-1.0)));
  CHECK(eval1("exponential(rate=lam, t=10)", 1000, p) == doctest::Approx(-std::expm1(-1e-2)));
  CHECK(eval1("weibull(scale=100, shape=2)", 10) == doctest::Approx(-std::expm1(-0.01)));
  CHECK(eval1("periodic_test(rate=1e-3, interval=100)", 250) == doctest::Approx(-std::expm1(-0.05)));
  CHECK(eval1("lognormal(mean=2e-5, ef=3)") == doctest::Approx(2e-5));  // point value = mean
  CHECK(eval1("uniform(1, 3)") == 2);
}

TEST_CASE("expressions: errors are readable") {
  CHECK_THROWS_WITH_AS(eval1("1 +"), doctest::Contains("unexpected end"), vibefta::Error);
  CHECK_THROWS_WITH_AS(eval1("foo(1)"), doctest::Contains("unknown function"), vibefta::Error);
  CHECK_THROWS_WITH_AS(eval1("exponential(speed=1)"), doctest::Contains("unknown argument"), vibefta::Error);
  CHECK_THROWS_WITH_AS(eval1("x + 1"), doctest::Contains("unknown parameter 'x'"), vibefta::Error);
  std::map<std::string, std::string> cyc = {{"a", "b + 1"}, {"b", "a"}};
  CHECK_THROWS_WITH_AS(eval1("a", 1, cyc), doctest::Contains("in terms of itself"), vibefta::Error);
}

TEST_CASE("expressions: round trip through printing") {
  for (const char* s : {"1 + 2 * 3", "(a + b) * c", "exponential(rate=lam)", "lognormal(mean=2e-5, ef=3, level=0.95)",
                        "a ^ (b ^ c)", "a - (b - c)", "`pump-a` / 2"}) {
    expr::Ast a = expr::parse(s);
    std::string printed = expr::to_string(a);
    expr::Ast b = expr::parse(printed);
    CHECK(expr::to_string(b) == printed);
  }
}

TEST_CASE("sampling is deterministic and independent of lane width") {
  expr::Program prog;
  expr::Compiler c(prog, nullptr);
  uint32_t r = c.compile("lognormal(mean=1e-3, ef=10)");
  std::vector<double> regs8(prog.nregs * 8, 0.0), regs1(prog.nregs, 0.0);
  prog.eval(regs8.data(), 8, expr::Mode::Sample, 42, 0);
  double mean = 0;
  for (int l = 0; l < 8; ++l) {
    prog.eval(regs1.data(), 1, expr::Mode::Sample, 42, (uint64_t)l);
    CHECK(regs1[r] == regs8[r * 8 + l]);
    mean += regs8[r * 8 + l];
  }
  CHECK(mean > 0);
}

static const char* kRobot = R"J({
  "format": "risk-mef", "version": "1.0", "name": "Mobile robot", "missionTime": 1000, "top": "robot_fails",
  "parameters": {"lambda_motor": 5e-6, "lambda_sensor": {"value": 2e-5, "unit": "1/h", "uncertainty": "lognormal(mean=2e-5, ef=3)"}, "beta_sensor": 0.05},
  "basicEvents": {"motor_left": {"label": "Left wheel motor fails", "rate": "lambda_motor"}, "motor_right": {"rate": "lambda_motor"},
                  "battery": {"rate": 1e-5, "repairRate": 0.1}, "software": 1e-4, "sensor_1": {}, "sensor_2": {}, "sensor_3": {}},
  "houseEvents": {"maintenance_mode": false},
  "gates": {"robot_fails": {"label": "Robot loses mission", "or": ["drive_fails", "sensing_lost", "software", "power_lost"]},
            "drive_fails": {"or": ["motor_left", "motor_right"]},
            "sensing_lost": {"atleast": 2, "of": ["sensor_1", "sensor_2", "sensor_3"]},
            "power_lost": {"and": ["battery", {"not": "maintenance_mode"}]}},
  "ccfGroups": {"sensors_ccf": {"model": "beta-factor", "members": ["sensor_1", "sensor_2", "sensor_3"], "rate": "lambda_sensor", "beta": "beta_sensor"}}
})J";

TEST_CASE("Risk-MEF JSON: read, validate, write, read again") {
  auto r = io::load_string(kRobot, io::Format::Json);
  REQUIRE(r.ok());
  CHECK(validate(r.model, r.diagnostics));
  CHECK(r.model.basic_events.size() == 7);
  CHECK(r.model.gates.size() == 5);  // includes the inline NOT gate
  CHECK(r.model.top_events() == std::vector<std::string>{"robot_fails"});
  std::string w = io::write_json(r.model);
  auto r2 = io::load_string(w, io::Format::Json);
  REQUIRE(r2.ok());
  CHECK(io::write_json(r2.model) == w);  // stable
  CHECK(w.find("{\"and\": [\"battery\", {\"not\": \"maintenance_mode\"}]}") != std::string::npos);
}

TEST_CASE("Risk-MEF JSON: strictness") {
  auto bad = [](const std::string& text, const char* code) {
    auto r = io::load_string(text, io::Format::Json);
    if (r.ok()) validate(r.model, r.diagnostics);
    bool found = false;
    for (auto& d : r.diagnostics) found |= d.code == code;
    CHECK_MESSAGE(found, "expected ", code, " for ", text);
  };
  bad(R"({"format":"risk-mef","version":"1.0","gates":{"g":{"or":["a"]}},"basicEvents":{"a":{"rates":1}}})", "E-UNKNOWN-KEY");
  bad(R"({"format":"risk-mef","version":"1.0","gates":{"g":{"or":["a"]},"g":{"and":["a"]}},"basicEvents":{"a":1}})", "E-DUPLICATE-KEY");
  bad(R"({"format":"risk-mef","version":"1.0","gates":{"g":{"or":["zz"]}}})", "E-UNDEFINED");
  bad(R"({"format":"risk-mef","version":"1.0","gates":{"g":{"or":["h"]},"h":{"and":["g"]}}})", "E-CYCLE");
  bad(R"({"format":"risk-mef","version":"1.0","gates":{"g":{"atleast":3,"of":["a","b"]}},"basicEvents":{"a":1,"b":1}})", "E-K-RANGE");
  bad(R"({"format":"risk-mef","version":"2.0","gates":{"g":{"or":["a"]}},"basicEvents":{"a":1}})", "E-VERSION");
  bad(R"({"format":"risk-mef","version":"1.0","eventTrees":{},"gates":{"g":{"or":["a"]}},"basicEvents":{"a":1}})", "E-UNKNOWN-KEY");
  bad(R"({"format":"risk-mef","version":"1.0", "gates": {)", "E-JSON");
}

TEST_CASE("Open-PSA: nested formulas, CCF, round trip") {
  const char* xml = R"X(<?xml version="1.0"?>
<opsa-mef><define-fault-tree name="FT">
 <define-gate name="top"><or><gate name="g1"/><and><basic-event name="a"/><not><basic-event name="b"/></not></and></or></define-gate>
 <define-gate name="g1"><atleast min="2"><basic-event name="c1"/><basic-event name="c2"/><basic-event name="c3"/></atleast></define-gate>
 <define-basic-event name="a"><exponential><parameter name="lam-a"/><system-mission-time/></exponential></define-basic-event>
 <define-basic-event name="b"><float value="0.01"/></define-basic-event>
</define-fault-tree><model-data>
 <define-parameter name="lam-a"><float value="1e-4"/></define-parameter>
 <define-CCF-group name="ccf" model="beta-factor"><members><basic-event name="c1"/><basic-event name="c2"/><basic-event name="c3"/></members>
  <distribution><float value="1e-3"/></distribution><factor level="3"><float value="0.1"/></factor></define-CCF-group>
</model-data></opsa-mef>)X";
  auto r = io::load_string(xml, io::Format::OpenPsa);
  REQUIRE(r.ok());
  CHECK(validate(r.model, r.diagnostics));
  const auto* a = r.model.find("a");
  REQUIRE(a);
  CHECK(r.model.basic_events[a->index].kind == BasicEvent::Kind::Rate);
  CHECK(r.model.basic_events[a->index].rate == "lam-a");
  CHECK(r.model.ccf_groups.size() == 1);
  CHECK(r.model.ccf_groups[0].probability == "0.001");
  std::string x2 = io::write_open_psa(r.model);
  auto r2 = io::load_string(x2, io::Format::OpenPsa);
  REQUIRE(r2.ok());
  CHECK(io::write_json(r2.model) == io::write_json(r.model));
}

TEST_CASE("Galileo: gates, voting, names") {
  const char* dft = "toplevel \"T\";\n\"T\" or \"A\" \"G\";\n\"G\" 2of3 \"B'\" \"C\" \"D\";\n"
                    "\"A\" lambda=0.5 dorm=0;\n\"B'\" prob=0.1;\n\"C\" lambda=1;\n\"D\" lambda=1;\n";
  auto r = io::load_string(dft, io::Format::Galileo);
  REQUIRE(r.ok());
  CHECK(validate(r.model, r.diagnostics));
  CHECK(r.model.find("B_prime"));
  CHECK(r.model.gates[1].op == GateOp::AtLeast);
  CHECK(r.model.gates[1].k == 2);
}

TEST_CASE("UTF-16 input is accepted") {
  std::string u8 = R"({"format":"risk-mef","version":"1.0","gates":{"g":{"or":["a"]}},"basicEvents":{"a":1}})";
  std::string u16 = "\xFF\xFE";
  for (char c : u8) {
    u16 += c;
    u16 += '\0';
  }
  auto r = io::load_string(u16, io::Format::Auto);
  CHECK(r.ok());
}
