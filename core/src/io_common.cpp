#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>
#include <strings.h>

#include "vibefta/io.hpp"

namespace vibefta::io {

std::string fmt_number(double v) {
  // Shortest round-trip digits; plain decimal notation for decimal exponents -3..14, otherwise
  // exponent form without '+' or leading zeros ("5e-6", "1e21"). Same rule as the web editor.
  // std::to_chars gives the shortest round-trip digits, correctly rounded (the same text as the
  // former search over printf("%.*e") precisions 1..17 with strtod, without the up to 17 passes).
  if (v == 0) return "0";
  if (!std::isfinite(v)) return v != v ? "nan" : (v > 0 ? "inf" : "-inf");
  char buf[64];
  char* end = std::to_chars(buf, buf + sizeof buf, v, std::chars_format::scientific).ptr;
  *end = '\0';
  char* e = std::find(buf, end, 'e');  // buf = [-]d[.ddd]e±XX, no trailing zeros
  const std::string mant(buf, e);
  const int exp10 = std::atoi(e + 1);
  if (exp10 >= -3 && exp10 < 15) {
    const int digits = (int)std::count_if(buf, e, [](char c) { return c >= '0' && c <= '9'; });
    const int decimals = std::max(0, digits - 1 - exp10);
    end = std::to_chars(buf, buf + sizeof buf, v, std::chars_format::fixed, decimals).ptr;
    std::string d(buf, end);
    if (d.find('.') != std::string::npos) {
      while (!d.empty() && d.back() == '0') d.pop_back();
      if (!d.empty() && d.back() == '.') d.pop_back();
    }
    return d;
  }
  return mant + "e" + std::to_string(exp10);
}

std::string read_file(const std::string& path) {
  std::ifstream f(path, std::ios::binary);
  if (!f) throw Error("cannot open '" + path + "'");
  std::ostringstream ss;
  ss << f.rdbuf();
  return ss.str();
}

void write_file(const std::string& path, const std::string& content) {
  std::ofstream f(path, std::ios::binary);
  if (!f) throw Error("cannot write '" + path + "'");
  f << content;
}

std::string to_utf8(std::string t) {
  if (t.size() >= 3 && (unsigned char)t[0] == 0xEF && (unsigned char)t[1] == 0xBB && (unsigned char)t[2] == 0xBF)
    return t.substr(3);
  bool le = t.size() >= 2 && (unsigned char)t[0] == 0xFF && (unsigned char)t[1] == 0xFE;
  bool be = t.size() >= 2 && (unsigned char)t[0] == 0xFE && (unsigned char)t[1] == 0xFF;
  if (!le && !be) return t;
  std::string out;
  out.reserve(t.size() / 2);
  auto unit = [&](size_t i) -> uint32_t {
    return le ? ((unsigned char)t[i] | ((unsigned char)t[i + 1] << 8)) : (((unsigned char)t[i] << 8) | (unsigned char)t[i + 1]);
  };
  for (size_t i = 2; i + 1 < t.size(); i += 2) {
    uint32_t c = unit(i);
    if (c >= 0xD800 && c < 0xDC00 && i + 3 < t.size()) {
      uint32_t lo = unit(i + 2);
      c = 0x10000 + ((c - 0xD800) << 10) + (lo - 0xDC00);
      i += 2;
    }
    if (c < 0x80) out += (char)c;
    else if (c < 0x800) {
      out += (char)(0xC0 | (c >> 6));
      out += (char)(0x80 | (c & 0x3F));
    } else if (c < 0x10000) {
      out += (char)(0xE0 | (c >> 12));
      out += (char)(0x80 | ((c >> 6) & 0x3F));
      out += (char)(0x80 | (c & 0x3F));
    } else {
      out += (char)(0xF0 | (c >> 18));
      out += (char)(0x80 | ((c >> 12) & 0x3F));
      out += (char)(0x80 | ((c >> 6) & 0x3F));
      out += (char)(0x80 | (c & 0x3F));
    }
  }
  return out;
}

const char* to_string(Format f) {
  switch (f) {
    case Format::Json: return "risk-mef-json";
    case Format::OpenPsa: return "open-psa-xml";
    case Format::Galileo: return "galileo";
    default: return "auto";
  }
}

Format detect_format(const std::string& path, const std::string& content) {
  auto ends = [&](const char* ext) {
    size_t n = std::strlen(ext);
    return path.size() >= n && strcasecmp(path.c_str() + path.size() - n, ext) == 0;
  };
  if (ends(".json")) return Format::Json;
  if (ends(".xml") || ends(".opsa")) return Format::OpenPsa;
  if (ends(".dft") || ends(".galileo")) return Format::Galileo;
  size_t i = content.find_first_not_of(" \t\r\n");
  if (i != std::string::npos && content[i] == '{') return Format::Json;
  if (i != std::string::npos && content[i] == '<') return Format::OpenPsa;
  return Format::Galileo;
}

LoadResult load_string(std::string text, Format fmt) {
  LoadResult r;
  text = to_utf8(std::move(text));
  if (fmt == Format::Auto) fmt = detect_format("", text);
  try {
    switch (fmt) {
      case Format::Json: read_json(text, r); break;
      case Format::OpenPsa: read_open_psa(text, r); break;
      case Format::Galileo: read_galileo(text, r); break;
      case Format::Auto: break;
    }
  } catch (const Error& e) {
    r.diagnostics.push_back({Diagnostic::Error, "E-PARSE", e.what(), ""});
  }
  r.model.build_index(&r.diagnostics);
  return r;
}

LoadResult load_file(const std::string& path, Format fmt) {
  std::string text = to_utf8(read_file(path));
  if (fmt == Format::Auto) fmt = detect_format(path, text);
  return load_string(std::move(text), fmt);
}

}  // namespace vibefta::io
