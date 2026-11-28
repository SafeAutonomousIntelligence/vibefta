// fta — model input/output: Risk-MEF JSON (native), Open-PSA MEF XML, Galileo.
#pragma once

#include <string>
#include <vector>

#include "vibefta/model.hpp"

namespace vibefta::io {

enum class Format { Auto, Json, OpenPsa, Galileo };

struct LoadResult {
  Model model;
  std::vector<Diagnostic> diagnostics;
  bool ok() const {
    for (auto& d : diagnostics)
      if (d.severity == Diagnostic::Error) return false;
    return true;
  }
};

Format detect_format(const std::string& path, const std::string& content);
const char* to_string(Format f);

/// Parses text in the given format. Input problems are reported as diagnostics (never thrown).
LoadResult load_string(std::string text, Format fmt);
LoadResult load_file(const std::string& path, Format fmt = Format::Auto);

/// Risk-MEF JSON writer (human-readable layout of FORMAT.md).
std::string write_json(const Model& m);
/// Open-PSA MEF XML writer (static fault trees).
std::string write_open_psa(const Model& m);

std::string read_file(const std::string& path);
void write_file(const std::string& path, const std::string& content);
/// Converts UTF-16 (with BOM) to UTF-8 and strips a UTF-8 BOM.
std::string to_utf8(std::string text);
/// Shortest round-trip decimal representation ("5e-06" style avoided: "5e-6").
std::string fmt_number(double v);

// format-specific readers (used by load_string)
void read_json(const std::string& text, LoadResult& out);
void read_open_psa(const std::string& text, LoadResult& out);
void read_galileo(const std::string& text, LoadResult& out);

}  // namespace vibefta::io
