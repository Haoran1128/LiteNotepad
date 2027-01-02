#include <windows.h>
#include <bcrypt.h>
#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <map>
#include <memory>
#include <string>
#include <unordered_set>
#include <utility>
#include <vector>

#pragma comment(lib, "bcrypt.lib")

namespace {

static std::string WideToUtf8(const std::wstring& w) {
    if (w.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return "";
    std::string out((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), &out[0], n, nullptr, nullptr);
    return out;
}

static std::wstring Utf8ToWide(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    if (n <= 0) return L"";
    std::wstring out((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), &out[0], n);
    return out;
}

static char* AllocCopy(const std::string& s, int* out_len) {
    if (out_len) *out_len = (int)s.size();
    char* p = (char*)malloc(s.size() + 1);
    if (!p) return nullptr;
    if (!s.empty()) memcpy(p, s.data(), s.size());
    p[s.size()] = '\0';
    return p;
}

static std::string TrimAscii(const std::string& s) {
    size_t a = 0;
    size_t b = s.size();
    while (a < b && (s[a] == ' ' || s[a] == '\t' || s[a] == '\r' || s[a] == '\n' || s[a] == '\f' || s[a] == '\v')) ++a;
    while (b > a && (s[b - 1] == ' ' || s[b - 1] == '\t' || s[b - 1] == '\r' || s[b - 1] == '\n' || s[b - 1] == '\f' || s[b - 1] == '\v')) --b;
    return s.substr(a, b - a);
}

static std::string AsciiLower(std::string s) {
    for (auto& c : s) {
        if (c >= 'A' && c <= 'Z') c = (char)(c - 'A' + 'a');
    }
    return s;
}

static std::string AsciiUpper(std::string s) {
    for (auto& c : s) {
        if (c >= 'a' && c <= 'z') c = (char)(c - 'a' + 'A');
    }
    return s;
}

static std::string UnsupportedCaseFold(const std::string& s) {
    return AsciiLower(s);
}

struct Options {
    std::map<std::string, std::string> values;
    std::string Get(const std::string& key, const std::string& def) const {
        auto it = values.find(key);
        return it == values.end() ? def : it->second;
    }
    bool Flag(const std::string& key) const {
        auto it = values.find(key);
        if (it == values.end()) return false;
        std::string v = AsciiLower(it->second);
        return v == "1" || v == "true" || v == "yes" || v == "on";
    }
    int Int(const std::string& key, int def) const {
        auto it = values.find(key);
        if (it == values.end()) return def;
        try {
            size_t idx = 0;
            int value = std::stoi(it->second, &idx);
            while (idx < it->second.size() && (it->second[idx] == ' ' || it->second[idx] == '\t')) ++idx;
            if (idx != it->second.size()) return def;
            return value;
        } catch (...) {
            return def;
        }
    }
};

static Options ParseOptions(const std::string& text) {
    Options opts;
    size_t pos = 0;
    while (pos <= text.size()) {
        size_t end = text.find('\n', pos);
        if (end == std::string::npos) end = text.size();
        std::string line = text.substr(pos, end - pos);
        if (!line.empty() && line.back() == '\r') line.pop_back();
        size_t eq = line.find('=');
        if (eq != std::string::npos && eq > 0) {
            opts.values[line.substr(0, eq)] = line.substr(eq + 1);
        }
        if (end == text.size()) break;
        pos = end + 1;
    }
    return opts;
}

static void AppendUtf8(uint32_t cp, std::string& out) {
    if (cp <= 0x7F) {
        out.push_back((char)cp);
    } else if (cp <= 0x7FF) {
        out.push_back((char)(0xC0 | (cp >> 6)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    } else if (cp <= 0xFFFF) {
        out.push_back((char)(0xE0 | (cp >> 12)));
        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    } else {
        out.push_back((char)(0xF0 | (cp >> 18)));
        out.push_back((char)(0x80 | ((cp >> 12) & 0x3F)));
        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    }
}

static std::vector<uint32_t> DecodeUtf8(const std::string& s) {
    std::vector<uint32_t> out;
    out.reserve(s.size());
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x80) {
            out.push_back(c);
            ++i;
        } else if ((c & 0xE0) == 0xC0 && i + 1 < s.size() && ((unsigned char)s[i + 1] & 0xC0) == 0x80) {
            uint32_t cp = ((uint32_t)(c & 0x1F) << 6) | ((unsigned char)s[i + 1] & 0x3F);
            out.push_back(cp);
            i += 2;
        } else if ((c & 0xF0) == 0xE0 && i + 2 < s.size() &&
                   ((unsigned char)s[i + 1] & 0xC0) == 0x80 &&
                   ((unsigned char)s[i + 2] & 0xC0) == 0x80) {
            uint32_t cp = ((uint32_t)(c & 0x0F) << 12) |
                          ((uint32_t)((unsigned char)s[i + 1] & 0x3F) << 6) |
                          ((unsigned char)s[i + 2] & 0x3F);
            out.push_back(cp);
            i += 3;
        } else if ((c & 0xF8) == 0xF0 && i + 3 < s.size() &&
                   ((unsigned char)s[i + 1] & 0xC0) == 0x80 &&
                   ((unsigned char)s[i + 2] & 0xC0) == 0x80 &&
                   ((unsigned char)s[i + 3] & 0xC0) == 0x80) {
            uint32_t cp = ((uint32_t)(c & 0x07) << 18) |
                          ((uint32_t)((unsigned char)s[i + 1] & 0x3F) << 12) |
                          ((uint32_t)((unsigned char)s[i + 2] & 0x3F) << 6) |
                          ((unsigned char)s[i + 3] & 0x3F);
            out.push_back(cp);
            i += 4;
        } else {
            out.push_back(0xFFFD);
            ++i;
        }
    }
    return out;
}

static bool IsValidUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = (unsigned char)s[i];
        if (c <= 0x7F) {
            ++i;
        } else if (c >= 0xC2 && c <= 0xDF) {
            if (i + 1 >= s.size() || ((unsigned char)s[i + 1] & 0xC0) != 0x80) return false;
            i += 2;
        } else if (c == 0xE0) {
            if (i + 2 >= s.size()) return false;
            unsigned char b1 = (unsigned char)s[i + 1];
            unsigned char b2 = (unsigned char)s[i + 2];
            if (b1 < 0xA0 || b1 > 0xBF || (b2 & 0xC0) != 0x80) return false;
            i += 3;
        } else if ((c >= 0xE1 && c <= 0xEC) || c == 0xEE || c == 0xEF) {
            if (i + 2 >= s.size() || ((unsigned char)s[i + 1] & 0xC0) != 0x80 ||
                ((unsigned char)s[i + 2] & 0xC0) != 0x80) return false;
            i += 3;
        } else if (c == 0xED) {
            if (i + 2 >= s.size()) return false;
            unsigned char b1 = (unsigned char)s[i + 1];
            unsigned char b2 = (unsigned char)s[i + 2];
            if (b1 < 0x80 || b1 > 0x9F || (b2 & 0xC0) != 0x80) return false;
            i += 3;
        } else if (c == 0xF0) {
            if (i + 3 >= s.size()) return false;
            unsigned char b1 = (unsigned char)s[i + 1];
            unsigned char b2 = (unsigned char)s[i + 2];
            unsigned char b3 = (unsigned char)s[i + 3];
            if (b1 < 0x90 || b1 > 0xBF || (b2 & 0xC0) != 0x80 || (b3 & 0xC0) != 0x80) return false;
            i += 4;
        } else if (c >= 0xF1 && c <= 0xF3) {
            if (i + 3 >= s.size() || ((unsigned char)s[i + 1] & 0xC0) != 0x80 ||
                ((unsigned char)s[i + 2] & 0xC0) != 0x80 || ((unsigned char)s[i + 3] & 0xC0) != 0x80) return false;
            i += 4;
        } else if (c == 0xF4) {
            if (i + 3 >= s.size()) return false;
            unsigned char b1 = (unsigned char)s[i + 1];
            unsigned char b2 = (unsigned char)s[i + 2];
            unsigned char b3 = (unsigned char)s[i + 3];
            if (b1 < 0x80 || b1 > 0x8F || (b2 & 0xC0) != 0x80 || (b3 & 0xC0) != 0x80) return false;
            i += 4;
        } else {
            return false;
        }
    }
    return true;
}

static bool IsPyWhitespace(uint32_t cp) {
    if (cp == 0x09 || cp == 0x0A || cp == 0x0B || cp == 0x0C || cp == 0x0D || cp == 0x1C ||
        cp == 0x1D || cp == 0x1E || cp == 0x1F || cp == 0x20 || cp == 0x85 || cp == 0xA0 ||
        cp == 0x1680 || (cp >= 0x2000 && cp <= 0x200A) || cp == 0x2028 || cp == 0x2029 ||
        cp == 0x202F || cp == 0x205F || cp == 0x3000) {
        return true;
    }
    return false;
}

static std::string JsonEscapeString(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    out.push_back('"');
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    snprintf(buf, sizeof(buf), "\\u%04x", (unsigned)c);
                    out += buf;
                } else {
                    out.push_back((char)c);
                }
        }
    }
    out.push_back('"');
    return out;
}

struct JValue;
struct JValue {
    enum Type { Null, Bool, Number, String, Array, Object } type;
    bool b = false;
    std::string s;
    std::vector<std::unique_ptr<JValue>> arr;
    std::vector<std::pair<std::string, std::unique_ptr<JValue>>> obj;
    explicit JValue(Type t) : type(t) {}
};

struct JsonParser {
    const std::string& s;
    size_t pos = 0;
    bool failed = false;
    std::string message;

    explicit JsonParser(const std::string& src) : s(src) {}

    void Fail(const std::string& msg) {
        if (!failed) {
            failed = true;
            message = msg;
        }
    }

    size_t LineCol() const {
        size_t line = 1;
        size_t col = 1;
        for (size_t i = 0; i < pos && i < s.size(); ++i) {
            if (s[i] == '\n') {
                ++line;
                col = 1;
            } else {
                ++col;
            }
        }
        return line * 1000000 + col;
    }

    void SkipWs() {
        while (pos < s.size()) {
            char c = s[pos];
            if (c == ' ' || c == '\t' || c == '\n' || c == '\r') ++pos;
            else break;
        }
    }

    bool ParseHex4(uint32_t& value) {
        if (pos + 4 > s.size()) return false;
        value = 0;
        for (int i = 0; i < 4; ++i) {
            char c = s[pos + i];
            value <<= 4;
            if (c >= '0' && c <= '9') value |= (uint32_t)(c - '0');
            else if (c >= 'a' && c <= 'f') value |= (uint32_t)(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') value |= (uint32_t)(c - 'A' + 10);
            else return false;
        }
        pos += 4;
        return true;
    }

    bool ParseString(std::string& out) {
        if (pos >= s.size() || s[pos] != '"') {
            Fail("Expecting value");
            return false;
        }
        ++pos;
        out.clear();
        while (pos < s.size()) {
            unsigned char c = (unsigned char)s[pos++];
            if (c == '"') return true;
            if (c == '\\') {
                if (pos >= s.size()) {
                    Fail("Unterminated string starting at");
                    return false;
                }
                char e = s[pos++];
                switch (e) {
                    case '"': out.push_back('"'); break;
                    case '\\': out.push_back('\\'); break;
                    case '/': out.push_back('/'); break;
                    case 'b': out.push_back('\b'); break;
                    case 'f': out.push_back('\f'); break;
                    case 'n': out.push_back('\n'); break;
                    case 'r': out.push_back('\r'); break;
                    case 't': out.push_back('\t'); break;
                    case 'u': {
                        uint32_t cp = 0;
                        if (!ParseHex4(cp)) {
                            Fail("Invalid \\uXXXX escape");
                            return false;
                        }
                        if (cp >= 0xD800 && cp <= 0xDBFF) {
                            if (pos + 2 <= s.size() && s[pos] == '\\' && s[pos + 1] == 'u') {
                                pos += 2;
                                uint32_t lo = 0;
                                if (!ParseHex4(lo) || lo < 0xDC00 || lo > 0xDFFF) {
                                    Fail("Invalid \\uXXXX escape");
                                    return false;
                                }
                                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                            } else {
                                Fail("Invalid \\uXXXX escape");
                                return false;
                            }
                        } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                            Fail("Invalid \\uXXXX escape");
                            return false;
                        }
                        AppendUtf8(cp, out);
                        break;
                    }
                    default:
                        Fail("Invalid \\escape");
                        return false;
                }
            } else if (c < 0x20) {
                Fail("Invalid control character at");
                return false;
            } else {
                out.push_back((char)c);
            }
        }
        Fail("Unterminated string starting at");
        return false;
    }

    std::unique_ptr<JValue> ParseValue() {
        SkipWs();
        if (pos >= s.size()) {
            Fail("Expecting value");
            return nullptr;
        }
        char c = s[pos];
        if (c == '"') {
            std::string str;
            if (!ParseString(str)) return nullptr;
            auto node = std::make_unique<JValue>(JValue::String);
            node->s = std::move(str);
            return node;
        }
        if (c == '{') return ParseObject();
        if (c == '[') return ParseArray();
        if (s.compare(pos, 4, "true") == 0) {
            pos += 4;
            auto node = std::make_unique<JValue>(JValue::Bool);
            node->b = true;
            return node;
        }
        if (s.compare(pos, 5, "false") == 0) {
            pos += 5;
            auto node = std::make_unique<JValue>(JValue::Bool);
            node->b = false;
            return node;
        }
        if (s.compare(pos, 4, "null") == 0) {
            pos += 4;
            return std::make_unique<JValue>(JValue::Null);
        }
        if (c == '-' || (c >= '0' && c <= '9')) {
            size_t start = pos;
            if (s[pos] == '-') ++pos;
            if (pos >= s.size() || !(s[pos] >= '0' && s[pos] <= '9')) {
                Fail("Expecting value");
                return nullptr;
            }
            if (s[pos] == '0') {
                ++pos;
                if (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') {
                    Fail("Extra data");
                    return nullptr;
                }
            } else {
                while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') ++pos;
            }
            if (pos < s.size() && s[pos] == '.') {
                ++pos;
                if (pos >= s.size() || !(s[pos] >= '0' && s[pos] <= '9')) {
                    Fail("Expecting value");
                    return nullptr;
                }
                while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') ++pos;
            }
            if (pos < s.size() && (s[pos] == 'e' || s[pos] == 'E')) {
                ++pos;
                if (pos < s.size() && (s[pos] == '+' || s[pos] == '-')) ++pos;
                if (pos >= s.size() || !(s[pos] >= '0' && s[pos] <= '9')) {
                    Fail("Expecting value");
                    return nullptr;
                }
                while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') ++pos;
            }
            auto node = std::make_unique<JValue>(JValue::Number);
            node->s = s.substr(start, pos - start);
            return node;
        }
        Fail("Expecting value");
        return nullptr;
    }

    std::unique_ptr<JValue> ParseArray() {
        ++pos;
        auto node = std::make_unique<JValue>(JValue::Array);
        SkipWs();
        if (pos < s.size() && s[pos] == ']') {
            ++pos;
            return node;
        }
        while (true) {
            SkipWs();
            auto item = ParseValue();
            if (!item) return nullptr;
            node->arr.push_back(std::move(item));
            SkipWs();
            if (pos >= s.size()) {
                Fail("Expecting ',' delimiter");
                return nullptr;
            }
            if (s[pos] == ',') {
                ++pos;
                continue;
            }
            if (s[pos] == ']') {
                ++pos;
                return node;
            }
            Fail("Expecting ',' delimiter");
            return nullptr;
        }
    }

    std::unique_ptr<JValue> ParseObject() {
        ++pos;
        auto node = std::make_unique<JValue>(JValue::Object);
        SkipWs();
        if (pos < s.size() && s[pos] == '}') {
            ++pos;
            return node;
        }
        while (true) {
            SkipWs();
            if (pos >= s.size() || s[pos] != '"') {
                Fail("Expecting property name enclosed in double quotes");
                return nullptr;
            }
            std::string key;
            if (!ParseString(key)) return nullptr;
            SkipWs();
            if (pos >= s.size() || s[pos] != ':') {
                Fail("Expecting ':' delimiter");
                return nullptr;
            }
            ++pos;
            auto val = ParseValue();
            if (!val) return nullptr;
            node->obj.emplace_back(std::move(key), std::move(val));
            SkipWs();
            if (pos >= s.size()) {
                Fail("Expecting ',' delimiter");
                return nullptr;
            }
            if (s[pos] == ',') {
                ++pos;
                continue;
            }
            if (s[pos] == '}') {
                ++pos;
                return node;
            }
            Fail("Expecting ',' delimiter");
            return nullptr;
        }
    }
};

static void DumpJson(const JValue& v, int indent, int level, std::string& out) {
    switch (v.type) {
        case JValue::Null: out += "null"; break;
        case JValue::Bool: out += v.b ? "true" : "false"; break;
        case JValue::Number: out += v.s; break;
        case JValue::String: out += JsonEscapeString(v.s); break;
        case JValue::Array: {
            if (v.arr.empty()) {
                out += "[]";
                break;
            }
            out += "[\n";
            for (size_t i = 0; i < v.arr.size(); ++i) {
                out.append((size_t)(level + 1) * (size_t)indent, ' ');
                DumpJson(*v.arr[i], indent, level + 1, out);
                if (i + 1 < v.arr.size()) out += ",";
                out += "\n";
            }
            out.append((size_t)level * (size_t)indent, ' ');
            out += "]";
            break;
        }
        case JValue::Object: {
            if (v.obj.empty()) {
                out += "{}";
                break;
            }
            out += "{\n";
            for (size_t i = 0; i < v.obj.size(); ++i) {
                out.append((size_t)(level + 1) * (size_t)indent, ' ');
                out += JsonEscapeString(v.obj[i].first);
                out += ": ";
                DumpJson(*v.obj[i].second, indent, level + 1, out);
                if (i + 1 < v.obj.size()) out += ",";
                out += "\n";
            }
            out.append((size_t)level * (size_t)indent, ' ');
            out += "}";
            break;
        }
    }
}

static bool FormatJsonText(const std::string& text, int indent, std::string& out, std::string& err) {
    if (indent < 0) indent = 0;
    if (indent > 32) indent = 32;
    JsonParser parser(text);
    parser.SkipWs();
    auto root = parser.ParseValue();
    if (!root) {
        if (parser.pos >= text.size() && !parser.failed) parser.Fail("Expecting value");
        size_t lc = parser.LineCol();
        long long line = (long long)(lc / 1000000);
        long long col = (long long)(lc % 1000000);
        err = "Invalid JSON: " + (parser.message.empty() ? "Expecting value" : parser.message) +
              " (line " + std::to_string(line) + ", column " + std::to_string(col) + ")";
        return false;
    }
    parser.SkipWs();
    if (parser.pos != text.size()) {
        parser.Fail("Extra data");
        size_t lc = parser.LineCol();
        long long line = (long long)(lc / 1000000);
        long long col = (long long)(lc % 1000000);
        err = "Invalid JSON: Extra data (line " + std::to_string(line) + ", column " + std::to_string(col) + ")";
        return false;
    }
    out.clear();
    DumpJson(*root, indent, 0, out);
    return true;
}

static bool IsXmlSpaceChar(char c) {
    return c == ' ' || c == '\t' || c == '\r' || c == '\n';
}

static bool IsXmlNameStart(unsigned char c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_' || c == ':' || c >= 0x80;
}

static bool IsXmlNameChar(unsigned char c) {
    return IsXmlNameStart(c) || (c >= '0' && c <= '9') || c == '-' || c == '.';
}

static bool ValidateEntities(const std::string& value, bool attr, std::string& err) {
    size_t i = 0;
    while (i < value.size()) {
        unsigned char c = (unsigned char)value[i];
        if (attr && c == '<') {
            err = "attributes construct error";
            return false;
        }
        if (c != '&') {
            ++i;
            continue;
        }
        size_t semi = value.find(';', i + 1);
        if (semi == std::string::npos) {
            err = "not well-formed (invalid token)";
            return false;
        }
        std::string body = value.substr(i + 1, semi - i - 1);
        bool ok = false;
        if (!body.empty() && body[0] == '#') {
            if (body.size() > 1 && (body[1] == 'x' || body[1] == 'X')) {
                ok = body.size() > 2;
                for (size_t k = 2; k < body.size() && ok; ++k) {
                    char ch = body[k];
                    if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f') || (ch >= 'A' && ch <= 'F'))) ok = false;
                }
            } else {
                ok = body.size() > 1;
                for (size_t k = 1; k < body.size() && ok; ++k) {
                    if (!(body[k] >= '0' && body[k] <= '9')) ok = false;
                }
            }
        } else if (!body.empty() && IsXmlNameStart((unsigned char)body[0])) {
            ok = true;
            for (size_t k = 1; k < body.size() && ok; ++k) {
                if (!IsXmlNameChar((unsigned char)body[k])) ok = false;
            }
        }
        if (!ok) {
            err = "not well-formed (invalid token)";
            return false;
        }
        i = semi + 1;
    }
    return true;
}

struct XmlNode {
    enum Kind { Element, Text, Comment, PI, CData, DocType } kind;
    std::string name;
    std::vector<std::pair<std::string, std::string>> attrs;
    bool self_closing = false;
    std::string raw;
    std::vector<std::unique_ptr<XmlNode>> children;
    explicit XmlNode(Kind k) : kind(k) {}
};

struct XmlParser {
    const std::string& s;
    size_t pos = 0;
    std::string err;
    bool failed = false;
    int depth = 0;

    explicit XmlParser(const std::string& src) : s(src) {}

    void Fail(const std::string& msg) {
        if (!failed) {
            failed = true;
            err = msg;
        }
    }

    bool StartsWith(const char* lit) const {
        size_t n = strlen(lit);
        return pos + n <= s.size() && s.compare(pos, n, lit) == 0;
    }

    size_t SkipSpace() {
        size_t start = pos;
        while (pos < s.size() && IsXmlSpaceChar(s[pos])) ++pos;
        return pos - start;
    }

    std::string ParseName() {
        if (pos >= s.size() || !IsXmlNameStart((unsigned char)s[pos])) {
            Fail("not well-formed (invalid token)");
            return "";
        }
        size_t start = pos++;
        while (pos < s.size() && IsXmlNameChar((unsigned char)s[pos])) ++pos;
        return s.substr(start, pos - start);
    }

    std::unique_ptr<XmlNode> ParseComment() {
        size_t start = pos;
        size_t end = s.find("-->", pos + 4);
        if (end == std::string::npos) {
            Fail("not well-formed (invalid token)");
            return nullptr;
        }
        pos = end + 3;
        auto node = std::make_unique<XmlNode>(XmlNode::Comment);
        node->raw = s.substr(start, pos - start);
        return node;
    }

    std::unique_ptr<XmlNode> ParsePI() {
        size_t start = pos;
        size_t end = s.find("?>", pos + 2);
        if (end == std::string::npos) {
            Fail("not well-formed (invalid token)");
            return nullptr;
        }
        pos = end + 2;
        auto node = std::make_unique<XmlNode>(XmlNode::PI);
        node->raw = s.substr(start, pos - start);
        return node;
    }

    std::unique_ptr<XmlNode> ParseCData() {
        size_t start = pos;
        size_t end = s.find("]]>", pos + 9);
        if (end == std::string::npos) {
            Fail("not well-formed (invalid token)");
            return nullptr;
        }
        pos = end + 3;
        auto node = std::make_unique<XmlNode>(XmlNode::CData);
        node->raw = s.substr(start, pos - start);
        return node;
    }

    std::unique_ptr<XmlNode> ParseDocType() {
        size_t start = pos;
        int bracket = 0;
        char quote = 0;
        ++pos;
        while (pos < s.size()) {
            char c = s[pos++];
            if (quote) {
                if (c == quote) quote = 0;
                continue;
            }
            if (c == '"' || c == '\'') {
                quote = c;
            } else if (c == '[') {
                ++bracket;
            } else if (c == ']') {
                if (bracket > 0) --bracket;
            } else if (c == '>' && bracket == 0) {
                auto node = std::make_unique<XmlNode>(XmlNode::DocType);
                node->raw = s.substr(start, pos - start);
                return node;
            }
        }
        Fail("not well-formed (invalid token)");
        return nullptr;
    }

    bool ParseStartTag(std::unique_ptr<XmlNode>& node, bool& self_close) {
        if (pos >= s.size() || s[pos] != '<') return false;
        ++pos;
        std::string name = ParseName();
        if (failed) return false;
        auto el = std::make_unique<XmlNode>(XmlNode::Element);
        el->name = name;
        size_t ws = SkipSpace();
        while (true) {
            if (pos >= s.size()) {
                Fail("unclosed token");
                return false;
            }
            if (StartsWith("/>")) {
                pos += 2;
                self_close = true;
                break;
            }
            if (s[pos] == '>') {
                ++pos;
                self_close = false;
                break;
            }
            if (ws == 0) {
                Fail("attributes construct error");
                return false;
            }
            std::string attr_name = ParseName();
            if (failed) return false;
            SkipSpace();
            if (pos >= s.size() || s[pos] != '=') {
                Fail("not well-formed (invalid token)");
                return false;
            }
            ++pos;
            SkipSpace();
            if (pos >= s.size() || (s[pos] != '"' && s[pos] != '\'')) {
                Fail("not well-formed (invalid token)");
                return false;
            }
            char q = s[pos++];
            size_t start = pos;
            while (pos < s.size() && s[pos] != q) ++pos;
            if (pos >= s.size()) {
                Fail("unclosed token");
                return false;
            }
            std::string value = s.substr(start, pos - start);
            ++pos;
            for (const auto& existing : el->attrs) {
                if (existing.first == attr_name) {
                    Fail("duplicate attribute");
                    return false;
                }
            }
            std::string ent_err;
            if (!ValidateEntities(value, true, ent_err)) {
                Fail(ent_err);
                return false;
            }
            el->attrs.emplace_back(std::move(attr_name), std::move(value));
            ws = SkipSpace();
        }
        el->self_closing = self_close;
        node = std::move(el);
        return true;
    }

    std::string ParseCloseTag() {
        pos += 2;
        std::string name = ParseName();
        if (failed) return "";
        SkipSpace();
        if (pos >= s.size() || s[pos] != '>') {
            Fail("not well-formed (invalid token)");
            return "";
        }
        ++pos;
        return name;
    }

    std::unique_ptr<XmlNode> ParseElement() {
        auto node = std::make_unique<XmlNode>(XmlNode::Element);
        std::unique_ptr<XmlNode> parsed;
        bool self_close = false;
        if (!ParseStartTag(parsed, self_close)) return nullptr;
        if (self_close) return parsed;
        if (++depth > 256) {
            Fail("excessive depth");
            return nullptr;
        }
        while (true) {
            if (pos >= s.size()) {
                Fail("no element found");
                return nullptr;
            }
            if (s[pos] == '<') {
                if (StartsWith("</")) {
                    std::string close_name = ParseCloseTag();
                    if (failed) return nullptr;
                    if (close_name != parsed->name) {
                        Fail("mismatched tag");
                        return nullptr;
                    }
                    break;
                }
                if (StartsWith("<!--")) {
                    auto child = ParseComment();
                    if (failed) return nullptr;
                    parsed->children.push_back(std::move(child));
                } else if (StartsWith("<![CDATA[")) {
                    auto child = ParseCData();
                    if (failed) return nullptr;
                    parsed->children.push_back(std::move(child));
                } else if (StartsWith("<?")) {
                    auto child = ParsePI();
                    if (failed) return nullptr;
                    parsed->children.push_back(std::move(child));
                } else if (StartsWith("<!")) {
                    Fail("not well-formed (invalid token)");
                    return nullptr;
                } else {
                    auto child = ParseElement();
                    if (failed) return nullptr;
                    parsed->children.push_back(std::move(child));
                }
            } else {
                size_t next = s.find('<', pos);
                if (next == std::string::npos) next = s.size();
                std::string text = s.substr(pos, next - pos);
                pos = next;
                std::string ent_err;
                if (!ValidateEntities(text, false, ent_err)) {
                    Fail(ent_err);
                    return nullptr;
                }
                auto child = std::make_unique<XmlNode>(XmlNode::Text);
                child->raw = std::move(text);
                parsed->children.push_back(std::move(child));
            }
        }
        --depth;
        return parsed;
    }
};

static bool IsInlineTextNode(const std::unique_ptr<XmlNode>& node) {
    return node->kind == XmlNode::Text || node->kind == XmlNode::CData;
}

static std::string EscapeXmlAttr(const std::string& value) {
    std::string out;
    out.reserve(value.size() + 8);
    for (char c : value) {
        if (c == '"') out += "&quot;";
        else out.push_back(c);
    }
    return out;
}

static std::string BuildStartTag(const XmlNode& node, bool self_close) {
    std::string tag = "<" + node.name;
    for (const auto& attr : node.attrs) {
        tag += " ";
        tag += attr.first;
        tag += "=\"";
        tag += EscapeXmlAttr(attr.second);
        tag += "\"";
    }
    tag += self_close ? "/>" : ">";
    return tag;
}

static void FormatXmlNode(const XmlNode& node, int indent, int level, std::vector<std::string>& lines) {
    std::string pad((size_t)level * (size_t)indent, ' ');
    if (node.kind != XmlNode::Element) {
        if (node.kind == XmlNode::Text) {
            std::string trimmed = TrimAscii(node.raw);
            if (!trimmed.empty()) lines.push_back(pad + trimmed);
        } else {
            lines.push_back(pad + node.raw);
        }
        return;
    }
    if (node.children.empty()) {
        lines.push_back(pad + BuildStartTag(node, true));
        return;
    }
    bool all_inline = true;
    for (const auto& child : node.children) {
        if (!IsInlineTextNode(child)) {
            all_inline = false;
            break;
        }
    }
    if (all_inline) {
        std::string content;
        for (const auto& child : node.children) {
            if (child->kind == XmlNode::Text) content += child->raw;
            else content += child->raw;
        }
        if (TrimAscii(content).empty()) {
            lines.push_back(pad + BuildStartTag(node, true));
        } else {
            lines.push_back(pad + BuildStartTag(node, false) + content + "</" + node.name + ">");
        }
        return;
    }
    lines.push_back(pad + BuildStartTag(node, false));
    for (const auto& child : node.children) {
        if (child->kind == XmlNode::Text) {
            if (TrimAscii(child->raw).empty()) continue;
            lines.push_back(std::string((size_t)(level + 1) * (size_t)indent, ' ') + TrimAscii(child->raw));
        } else {
            FormatXmlNode(*child, indent, level + 1, lines);
        }
    }
    lines.push_back(pad + "</" + node.name + ">");
}

static bool FormatXmlText(const std::string& text, int indent, std::string& out, std::string& err) {
    if (TrimAscii(text).empty()) {
        err = "XML input is empty.";
        return false;
    }
    if (indent < 0) indent = 0;
    if (indent > 32) indent = 32;
    XmlParser parser(text);
    if (text.size() >= 3 && (unsigned char)text[0] == 0xEF &&
        (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) {
        parser.pos = 3;
    }
    std::string xml_decl;
    std::vector<std::unique_ptr<XmlNode>> top_nodes;
    bool has_root = false;
    while (parser.pos < text.size()) {
        parser.SkipSpace();
        if (parser.pos >= text.size()) break;
        if (parser.StartsWith("<?xml") &&
            (parser.pos + 5 < text.size() ? IsXmlSpaceChar(text[parser.pos + 5]) || text[parser.pos + 5] == '?' : true)) {
            auto node = parser.ParsePI();
            if (parser.failed) break;
            xml_decl = node->raw;
            continue;
        }
        if (parser.StartsWith("<!--")) {
            auto node = parser.ParseComment();
            if (parser.failed) break;
            top_nodes.push_back(std::move(node));
        } else if (parser.StartsWith("<!DOCTYPE")) {
            auto node = parser.ParseDocType();
            if (parser.failed) break;
            top_nodes.push_back(std::move(node));
        } else if (parser.StartsWith("<?")) {
            auto node = parser.ParsePI();
            if (parser.failed) break;
            top_nodes.push_back(std::move(node));
        } else if (parser.StartsWith("<![CDATA[") || parser.StartsWith("<!")) {
            parser.Fail("not well-formed (invalid token)");
            break;
        } else if (text[parser.pos] == '<') {
            if (parser.StartsWith("</")) {
                parser.Fail("not well-formed (invalid token)");
                break;
            }
            if (has_root) {
                parser.Fail("junk after document element");
                break;
            }
            auto node = parser.ParseElement();
            if (parser.failed) break;
            has_root = true;
            top_nodes.push_back(std::move(node));
        } else {
            size_t next = text.find('<', parser.pos);
            if (next == std::string::npos) next = text.size();
            std::string chunk = text.substr(parser.pos, next - parser.pos);
            if (!TrimAscii(chunk).empty()) {
                parser.Fail(has_root ? "junk after document element" : "not well-formed (invalid token)");
                break;
            }
            parser.pos = next;
        }
    }
    if (parser.failed) {
        err = "Invalid XML: " + parser.err;
        return false;
    }
    if (!has_root) {
        err = "Invalid XML: no element found";
        return false;
    }
    std::vector<std::string> lines;
    lines.push_back(xml_decl.empty() ? "<?xml version=\"1.0\" ?>" : xml_decl);
    for (const auto& node : top_nodes) {
        if (node->kind == XmlNode::DocType) {
            lines.push_back(node->raw);
        } else {
            FormatXmlNode(*node, indent, 0, lines);
        }
    }
    out.clear();
    for (size_t i = 0; i < lines.size(); ++i) {
        if (lines[i].empty()) continue;
        if (!out.empty()) out += "\n";
        out += lines[i];
    }
    return true;
}

struct LinePart {
    std::string body;
    std::string ending;
};

static std::vector<LinePart> SplitLinesKeepEnds(const std::string& text) {
    std::vector<LinePart> parts;
    size_t pos = 0;
    while (pos < text.size()) {
        size_t idx = pos;
        while (idx < text.size() && text[idx] != '\r' && text[idx] != '\n') ++idx;
        LinePart part;
        part.body = text.substr(pos, idx - pos);
        if (idx >= text.size()) {
            pos = text.size();
        } else if (text[idx] == '\r' && idx + 1 < text.size() && text[idx + 1] == '\n') {
            part.ending = "\r\n";
            pos = idx + 2;
        } else {
            part.ending = text.substr(idx, 1);
            pos = idx + 1;
        }
        parts.push_back(std::move(part));
    }
    return parts;
}

static std::string JoinNormalizedLines(const std::vector<std::string>& lines, bool trailing) {
    std::string out;
    for (size_t i = 0; i < lines.size(); ++i) {
        if (i) out.push_back('\n');
        out += lines[i];
    }
    if (trailing && !lines.empty()) out.push_back('\n');
    return out;
}

static bool SplitLinesForSort(const std::string& text, std::vector<std::string>& lines, bool& trailing) {
    lines.clear();
    trailing = false;
    if (text.empty()) return true;
    trailing = text.back() == '\n' || text.back() == '\r';
    for (const LinePart& part : SplitLinesKeepEnds(text)) lines.push_back(part.body);
    return true;
}

static bool SortLinesText(const std::string& text, bool descending, bool ignore_case,
                          bool remove_duplicates, std::string& out, std::string& err) {
    (void)err;
    std::vector<std::string> lines;
    bool trailing = false;
    SplitLinesForSort(text, lines, trailing);
    auto key_of = [ignore_case](const std::string& value) {
        return ignore_case ? UnsupportedCaseFold(value) : value;
    };
    std::stable_sort(lines.begin(), lines.end(), [&](const std::string& a, const std::string& b) {
        std::string ka = key_of(a);
        std::string kb = key_of(b);
        if (descending) return ka > kb;
        return ka < kb;
    });
    if (remove_duplicates) {
        std::unordered_set<std::string> seen;
        std::vector<std::string> filtered;
        for (const auto& line : lines) {
            std::string marker = key_of(line);
            if (seen.insert(marker).second) filtered.push_back(line);
        }
        lines = std::move(filtered);
    }
    out = JoinNormalizedLines(lines, trailing);
    return true;
}

static bool DedupeLinesText(const std::string& text, std::string& out, std::string& err) {
    (void)err;
    std::vector<std::string> lines;
    bool trailing = false;
    SplitLinesForSort(text, lines, trailing);
    std::unordered_set<std::string> seen;
    std::vector<std::string> result;
    for (const auto& line : lines) {
        if (seen.insert(line).second) result.push_back(line);
    }
    out = JoinNormalizedLines(result, trailing);
    return true;
}

static std::string TrimTrailingWhitespaceText(const std::string& text) {
    std::string out;
    for (const LinePart& part : SplitLinesKeepEnds(text)) {
        std::string body = part.body;
        while (!body.empty() && (body.back() == ' ' || body.back() == '\t')) body.pop_back();
        out += body;
        out += part.ending;
    }
    return out;
}

static std::string MapLineBodies(const std::string& text, const std::string& style) {
    std::string out;
    for (LinePart part : SplitLinesKeepEnds(text)) {
        const std::string& body = part.body;
        std::string mapped = body;
        if (style == "Title Case") {
            mapped.clear();
            bool prev_alpha = false;
            for (unsigned char c : body) {
                if (c >= 'A' && c <= 'Z') {
                    if (prev_alpha) mapped.push_back((char)(c - 'A' + 'a'));
                    else mapped.push_back((char)c);
                    prev_alpha = true;
                } else if (c >= 'a' && c <= 'z') {
                    if (prev_alpha) mapped.push_back((char)c);
                    else mapped.push_back((char)(c - 'a' + 'A'));
                    prev_alpha = true;
                } else {
                    mapped.push_back((char)c);
                    prev_alpha = false;
                }
            }
        } else if (style == "Sentence case") {
            size_t idx = std::string::npos;
            for (size_t i = 0; i < body.size(); ++i) {
                if ((body[i] >= 'A' && body[i] <= 'Z') || (body[i] >= 'a' && body[i] <= 'z')) {
                    idx = i;
                    break;
                }
            }
            if (idx != std::string::npos) {
                mapped = body;
                char first = mapped[idx];
                if (first >= 'a' && first <= 'z') mapped[idx] = (char)(first - 'a' + 'A');
                for (size_t i = idx + 1; i < mapped.size(); ++i) {
                    if (mapped[i] >= 'A' && mapped[i] <= 'Z') mapped[i] = (char)(mapped[i] - 'A' + 'a');
                }
            }
        } else if (style == "snake_case" || style == "kebab-case" || style == "camelCase" || style == "PascalCase") {
            size_t lead_end = 0;
            while (lead_end < body.size() && IsPyWhitespace((unsigned char)body[lead_end])) ++lead_end;
            size_t tail_start = body.size();
            while (tail_start > lead_end && IsPyWhitespace((unsigned char)body[tail_start - 1])) --tail_start;
            std::string lead = body.substr(0, lead_end);
            std::string core = body.substr(lead_end, tail_start - lead_end);
            std::string tail = body.substr(tail_start);
            if (!core.empty()) {
                std::vector<std::string> words;
                std::string cur;
                auto is_alnum = [](unsigned char c) {
                    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9');
                };
                auto flush = [&]() {
                    if (!cur.empty()) {
                        words.push_back(cur);
                        cur.clear();
                    }
                };
                for (size_t i = 0; i < core.size(); ++i) {
                    unsigned char c = (unsigned char)core[i];
                    if (!is_alnum(c)) {
                        flush();
                        continue;
                    }
                    if (c >= 'A' && c <= 'Z' && !cur.empty()) {
                        unsigned char prev = (unsigned char)cur.back();
                        bool prev_lower_digit = (prev >= 'a' && prev <= 'z') || (prev >= '0' && prev <= '9');
                        bool next_lower = i + 1 < core.size() && core[i + 1] >= 'a' && core[i + 1] <= 'z';
                        bool prev_upper = prev >= 'A' && prev <= 'Z';
                        if (prev_lower_digit || (prev_upper && next_lower)) flush();
                    }
                    cur.push_back((char)c);
                }
                flush();
                if (!words.empty()) {
                    if (style == "snake_case" || style == "kebab-case") {
                        std::string sep = style == "snake_case" ? "_" : "-";
                        std::string built;
                        for (size_t i = 0; i < words.size(); ++i) {
                            if (i) built += sep;
                            built += AsciiLower(words[i]);
                        }
                        mapped = lead + built + tail;
                    } else if (style == "camelCase") {
                        std::string built = AsciiLower(words[0]);
                        for (size_t i = 1; i < words.size(); ++i) {
                            built += AsciiUpper(words[i].substr(0, 1)) + AsciiLower(words[i].substr(1));
                        }
                        mapped = lead + built + tail;
                    } else {
                        std::string built;
                        for (const auto& w : words) {
                            built += AsciiUpper(w.substr(0, 1)) + AsciiLower(w.substr(1));
                        }
                        mapped = lead + built + tail;
                    }
                }
            }
        }
        out += mapped;
        out += part.ending;
    }
    return out;
}

static std::string MapUnicodeCase(const std::string& text, bool upper) {
    std::wstring w = Utf8ToWide(text);
    if (w.empty()) return text.empty() ? "" : text;
    DWORD flags = upper ? LCMAP_UPPERCASE : LCMAP_LOWERCASE;
    int need = LCMapStringEx(LOCALE_NAME_INVARIANT, flags, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr, 0);
    if (need <= 0) return upper ? AsciiUpper(text) : AsciiLower(text);
    std::wstring mapped((size_t)need + 1, L'\0');
    int got = LCMapStringEx(LOCALE_NAME_INVARIANT, flags, w.data(), (int)w.size(), &mapped[0], need + 1, nullptr, nullptr, 0);
    if (got <= 0) return upper ? AsciiUpper(text) : AsciiLower(text);
    while (got > 0 && mapped[(size_t)got - 1] == L'\0') --got;
    mapped.resize((size_t)got);
    return WideToUtf8(mapped);
}

static bool ConvertCaseText(const std::string& text, const std::string& style, std::string& out, std::string& err) {
    if (style == "UPPER CASE") {
        out = MapUnicodeCase(text, true);
        return true;
    }
    if (style == "lower case") {
        out = MapUnicodeCase(text, false);
        return true;
    }
    if (style == "Title Case" || style == "Sentence case" || style == "snake_case" ||
        style == "kebab-case" || style == "camelCase" || style == "PascalCase") {
        out = MapLineBodies(text, style);
        return true;
    }
    err = "Unknown case style: " + style;
    return false;
}

static std::string Base64EncodeText(const std::string& text) {
    static const char* table = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;
    out.reserve(((text.size() + 2) / 3) * 4);
    size_t i = 0;
    while (i + 2 < text.size()) {
        unsigned int v = ((unsigned char)text[i] << 16) | ((unsigned char)text[i + 1] << 8) | (unsigned char)text[i + 2];
        out.push_back(table[(v >> 18) & 63]);
        out.push_back(table[(v >> 12) & 63]);
        out.push_back(table[(v >> 6) & 63]);
        out.push_back(table[v & 63]);
        i += 3;
    }
    if (i < text.size()) {
        unsigned int v = (unsigned char)text[i] << 16;
        if (i + 1 < text.size()) v |= (unsigned char)text[i + 1] << 8;
        out.push_back(table[(v >> 18) & 63]);
        out.push_back(table[(v >> 12) & 63]);
        out.push_back(i + 1 < text.size() ? table[(v >> 6) & 63] : '=');
        out.push_back('=');
    }
    return out;
}

static int Base64Value(unsigned char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

static bool Base64DecodeText(const std::string& text, std::string& out, std::string& err) {
    std::string compact;
    for (unsigned char c : text) {
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == '\f' || c == '\v') continue;
        compact.push_back((char)c);
    }
    if (compact.empty()) {
        out.clear();
        return true;
    }
    if (compact.size() % 4 != 0) {
        err = "Invalid Base64 input: Incorrect padding";
        return false;
    }
    std::string decoded;
    for (size_t i = 0; i < compact.size(); i += 4) {
        bool last = i + 4 == compact.size();
        unsigned char c0 = (unsigned char)compact[i];
        unsigned char c1 = (unsigned char)compact[i + 1];
        unsigned char c2 = (unsigned char)compact[i + 2];
        unsigned char c3 = (unsigned char)compact[i + 3];
        int v0 = Base64Value(c0);
        int v1 = Base64Value(c1);
        if (v0 < 0 || v1 < 0) {
            err = "Invalid Base64 input: Only base64 data is allowed";
            return false;
        }
        if (c2 == '=') {
            if (!last || c3 != '=') {
                err = "Invalid Base64 input: Incorrect padding";
                return false;
            }
            decoded.push_back((char)((v0 << 2) | (v1 >> 4)));
        } else if (c3 == '=') {
            if (!last) {
                err = "Invalid Base64 input: Incorrect padding";
                return false;
            }
            int v2 = Base64Value(c2);
            if (v2 < 0) {
                err = "Invalid Base64 input: Only base64 data is allowed";
                return false;
            }
            decoded.push_back((char)((v0 << 2) | (v1 >> 4)));
            decoded.push_back((char)(((v1 & 15) << 4) | (v2 >> 2)));
        } else {
            int v2 = Base64Value(c2);
            int v3 = Base64Value(c3);
            if (v2 < 0 || v3 < 0) {
                err = "Invalid Base64 input: Only base64 data is allowed";
                return false;
            }
            decoded.push_back((char)((v0 << 2) | (v1 >> 4)));
            decoded.push_back((char)(((v1 & 15) << 4) | (v2 >> 2)));
            decoded.push_back((char)(((v2 & 3) << 6) | v3));
        }
    }
    if (!IsValidUtf8(decoded)) {
        err = "Decoded bytes are not valid UTF-8 text.";
        return false;
    }
    out = decoded;
    return true;
}

static std::string UrlEncodeText(const std::string& text) {
    static const char* hex = "0123456789ABCDEF";
    std::string out;
    for (unsigned char c : text) {
        bool unreserved = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
                          (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.' || c == '~';
        if (unreserved) {
            out.push_back((char)c);
        } else if (c == ' ') {
            out.push_back('+');
        } else {
            out.push_back('%');
            out.push_back(hex[c >> 4]);
            out.push_back(hex[c & 15]);
        }
    }
    return out;
}

static int HexValue(unsigned char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static std::string UrlDecodeText(const std::string& text) {
    std::string bytes;
    for (size_t i = 0; i < text.size(); ++i) {
        unsigned char c = (unsigned char)text[i];
        if (c == '+') {
            bytes.push_back(' ');
        } else if (c == '%' && i + 2 < text.size()) {
            int h1 = HexValue((unsigned char)text[i + 1]);
            int h2 = HexValue((unsigned char)text[i + 2]);
            if (h1 >= 0 && h2 >= 0) {
                bytes.push_back((char)((h1 << 4) | h2));
                i += 2;
            } else {
                bytes.push_back('%');
            }
        } else {
            bytes.push_back((char)c);
        }
    }
    if (bytes.empty()) return "";
    int n = MultiByteToWideChar(CP_UTF8, 0, bytes.data(), (int)bytes.size(), nullptr, 0);
    if (n <= 0) return bytes;
    std::wstring w((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, bytes.data(), (int)bytes.size(), &w[0], n);
    return WideToUtf8(w);
}

static bool HashText(const std::string& text, const std::string& algorithm, std::string& out, std::string& err) {
    LPCWSTR alg_id = nullptr;
    ULONG digest_size = 0;
    if (algorithm == "SHA-256") {
        alg_id = BCRYPT_SHA256_ALGORITHM;
        digest_size = 32;
    } else if (algorithm == "SHA-1") {
        alg_id = BCRYPT_SHA1_ALGORITHM;
        digest_size = 20;
    } else if (algorithm == "MD5") {
        alg_id = BCRYPT_MD5_ALGORITHM;
        digest_size = 16;
    } else if (algorithm == "SHA-512") {
        alg_id = BCRYPT_SHA512_ALGORITHM;
        digest_size = 64;
    } else {
        err = "Unknown hash algorithm: " + algorithm;
        return false;
    }
    BCRYPT_ALG_HANDLE hAlg = nullptr;
    NTSTATUS status = BCryptOpenAlgorithmProvider(&hAlg, alg_id, nullptr, 0);
    if (status < 0 || !hAlg) {
        err = "Failed to initialize hash provider.";
        return false;
    }
    unsigned char digest[64];
    unsigned char dummy = 0;
    PUCHAR input = text.empty() ? &dummy : (PUCHAR)text.data();
    status = BCryptHash(hAlg, nullptr, 0, input, (ULONG)text.size(), digest, digest_size);
    BCryptCloseAlgorithmProvider(hAlg, 0);
    if (status < 0) {
        err = "Failed to compute hash.";
        return false;
    }
    static const char* hex = "0123456789abcdef";
    out.clear();
    out.reserve(digest_size * 2);
    for (ULONG i = 0; i < digest_size; ++i) {
        out.push_back(hex[digest[i] >> 4]);
        out.push_back(hex[digest[i] & 15]);
    }
    return true;
}

static std::string TextStatistics(const std::string& text) {
    std::vector<uint32_t> cps = DecodeUtf8(text);
    size_t char_count = cps.size();
    size_t no_ws = 0;
    for (uint32_t cp : cps) {
        if (!IsPyWhitespace(cp)) ++no_ws;
    }
    size_t words = 0;
    size_t i = 0;
    while (i < cps.size()) {
        uint32_t cp = cps[i];
        bool word_char = (cp >= '0' && cp <= '9') || (cp >= 'A' && cp <= 'Z') ||
                         (cp >= 'a' && cp <= 'z') || cp == '_';
        if (word_char) {
            ++words;
            ++i;
            while (i < cps.size()) {
                uint32_t c2 = cps[i];
                bool wc = (c2 >= '0' && c2 <= '9') || (c2 >= 'A' && c2 <= 'Z') ||
                          (c2 >= 'a' && c2 <= 'z') || c2 == '_';
                if (!wc) break;
                ++i;
            }
        } else if (cp >= 0x4E00 && cp <= 0x9FFF) {
            ++words;
            ++i;
        } else {
            ++i;
        }
    }
    std::vector<LinePart> parts = text.empty() ? std::vector<LinePart>{} : SplitLinesKeepEnds(text);
    size_t line_count = text.empty() ? 0 : parts.size();
    size_t longest = 0;
    for (const LinePart& part : parts) {
        size_t len = DecodeUtf8(part.body).size();
        if (len > longest) longest = len;
    }
    size_t paragraphs = 0;
    if (!TrimAscii(text).empty()) {
        bool in_para = false;
        for (const LinePart& part : parts) {
            if (TrimAscii(part.body).empty()) {
                in_para = false;
            } else if (!in_para) {
                ++paragraphs;
                in_para = true;
            }
        }
    }
    std::string out;
    out += "Characters: " + std::to_string(char_count) + "\n";
    out += "Characters (no whitespace): " + std::to_string(no_ws) + "\n";
    out += "Words: " + std::to_string(words) + "\n";
    out += "Lines: " + std::to_string(line_count) + "\n";
    out += "Paragraphs: " + std::to_string(paragraphs) + "\n";
    out += "Longest line: " + std::to_string(longest) + "\n";
    out += "UTF-8 bytes: " + std::to_string(text.size());
    return out;
}

static bool ApplyTextOp(const std::string& op, const std::string& text, const std::string& options_text,
                        std::string& out, std::string& err) {
    Options opts = ParseOptions(options_text);
    if (op == "json_format") {
        int indent = opts.Int("indent", 2);
        return FormatJsonText(text, indent, out, err);
    }
    if (op == "xml_format") {
        int indent = opts.Int("indent", 2);
        return FormatXmlText(text, indent, out, err);
    }
    if (op == "sort_lines") {
        return SortLinesText(text, opts.Flag("descending"), opts.Flag("ignore_case"),
                             opts.Flag("remove_duplicates"), out, err);
    }
    if (op == "dedupe_lines") {
        return DedupeLinesText(text, out, err);
    }
    if (op == "trim_trailing") {
        out = TrimTrailingWhitespaceText(text);
        return true;
    }
    if (op == "convert_case") {
        return ConvertCaseText(text, opts.Get("case_style", "UPPER CASE"), out, err);
    }
    if (op == "base64_encode") {
        out = Base64EncodeText(text);
        return true;
    }
    if (op == "base64_decode") {
        return Base64DecodeText(text, out, err);
    }
    if (op == "url_encode") {
        out = UrlEncodeText(text);
        return true;
    }
    if (op == "url_decode") {
        out = UrlDecodeText(text);
        return true;
    }
    if (op == "hash") {
        return HashText(text, opts.Get("algorithm", "SHA-256"), out, err);
    }
    if (op == "statistics") {
        out = TextStatistics(text);
        return true;
    }
    err = "Unknown operation: " + op;
    return false;
}

}

extern "C" {

__declspec(dllexport) void np_text_free(void* p) {
    if (p) free(p);
}

__declspec(dllexport) char* np_text_apply(const char* op, const char* text, int text_len,
                                          const char* options, int options_len,
                                          int* out_len, int* ok) {
    if (ok) *ok = 0;
    std::string op_s = op ? std::string(op) : std::string();
    std::string text_s = (text && text_len > 0) ? std::string(text, (size_t)text_len) : std::string();
    std::string opts_s = (options && options_len > 0) ? std::string(options, (size_t)options_len) : std::string();
    std::string out;
    std::string err;
    bool success = ApplyTextOp(op_s, text_s, opts_s, out, err);
    if (success) {
        if (ok) *ok = 1;
        return AllocCopy(out, out_len);
    }
    return AllocCopy(err.empty() ? "Operation failed." : err, out_len);
}

}
