// fta — fault tree model (Risk-MEF JSON / Open-PSA MEF concepts).
#pragma once

#include <cstdint>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

namespace vibefta {

/// Unrecoverable input or internal error (converted to a status at the C API boundary).
struct Error : std::runtime_error {
  using std::runtime_error::runtime_error;
};

/// A problem found while reading or validating a model.
struct Diagnostic {
  enum Severity : uint8_t { Info, Warning, Error } severity = Error;
  std::string code;     // stable code, e.g. "E-UNDEFINED"
  std::string message;  // human-readable
  std::string where;    // element id or location ("line 12")
};

enum class GateOp : uint8_t {
  And, Or, AtLeast, Not, Nand, Nor, Xor, Iff, Null,
  // reserved for dynamic fault trees: parsed, preserved, refused by the static analyser
  Pand, Por, Spare, Fdep, Seq, Mutex,
};
const char* to_string(GateOp op);
bool parse_gate_op(const std::string& s, GateOp* out);
inline bool is_dynamic(GateOp op) { return op >= GateOp::Pand; }

struct Parameter {
  std::string id, label, unit, source;
  std::string value;        // expression (point value)
  std::string uncertainty;  // optional distribution expression
};

struct BasicEvent {
  enum class Kind : uint8_t { Unquantified, Probability, Rate } kind = Kind::Unquantified;
  std::string id, label, description, source;
  std::string probability;  // Kind::Probability: expression in t
  std::string rate;         // Kind::Rate: failure rate expression
  std::string repair_rate;  // Kind::Rate: optional repair rate (empty = non-repairable)
  double dormancy = 1.0;    // dynamic FT (Galileo), unused by static analysis
};

struct HouseEvent {
  std::string id, label;
  bool state = false;
};

/// A gate. Nested inline formulas are stored as separate *anonymous* gates (anonymous = true,
/// id "<parent>#<n>") so that every algorithm sees a flat gate list; the JSON writer re-nests them.
struct Gate {
  std::string id, label;
  GateOp op = GateOp::Or;
  int k = 0;  // AtLeast
  std::vector<std::string> inputs;
  bool anonymous = false;
};

struct CcfGroup {
  enum class Model : uint8_t { BetaFactor, Mgl, AlphaFactor, PhiFactor } model = Model::BetaFactor;
  std::string id, label;
  std::vector<std::string> members;
  std::string rate;         // rate scaling (default); exactly one of rate / probability
  std::string probability;  // Open-PSA probability scaling
  std::vector<std::string> factors;  // beta: [beta]; MGL: [beta, gamma, ...]; alpha/phi: per level 1..n
  bool staggered = false;            // alpha-factor testing scheme
};
const char* to_string(CcfGroup::Model m);
bool parse_ccf_model(const std::string& s, CcfGroup::Model* out);

enum class ElemKind : uint8_t { Gate, Basic, House, Param, Ccf };
struct ElemRef {
  ElemKind kind;
  uint32_t index;
};

struct Model {
  std::string name, description;
  std::string time_unit = "h";
  double mission_time = 1.0;
  bool mission_time_set = false;
  std::vector<std::string> tops;  // explicit tops (may be empty: inferred)
  std::vector<Parameter> parameters;
  std::vector<BasicEvent> basic_events;
  std::vector<HouseEvent> house_events;
  std::vector<Gate> gates;
  std::vector<CcfGroup> ccf_groups;

  /// Rebuilds the id index. Duplicate ids are reported as diagnostics (first definition wins).
  void build_index(std::vector<Diagnostic>* diags = nullptr);
  const ElemRef* find(const std::string& id) const {
    auto it = index_.find(id);
    return it == index_.end() ? nullptr : &it->second;
  }
  /// Explicit tops, or gates that are not inputs of other gates (non-anonymous).
  std::vector<std::string> top_events() const;

 private:
  std::unordered_map<std::string, ElemRef> index_;
};

/// Semantic validation; appends diagnostics, returns true if there is no error.
bool validate(const Model& m, std::vector<Diagnostic>& diags);

}  // namespace vibefta
