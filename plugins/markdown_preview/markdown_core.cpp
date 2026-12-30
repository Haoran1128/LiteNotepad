#define NOMINMAX
#include <string>
#include <vector>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <cctype>
#include <cstdlib>
#include <cmath>
#include <map>
#include <unordered_set>

#ifdef _WIN32
#  ifndef _WIN32_WINNT
#    define _WIN32_WINNT 0x0602
#  endif
#  define EXPORT extern "C" __declspec(dllexport)
#else
#  define EXPORT extern "C" __attribute__((visibility("default")))
#endif

static char* dup_string(const std::string& s, int* out_len) {
    char* r = (char*)malloc(s.size() + 1);
    if (!r) { if (out_len) *out_len = 0; return nullptr; }
    memcpy(r, s.data(), s.size());
    r[s.size()] = '\0';
    if (out_len) *out_len = (int)s.size();
    return r;
}

EXPORT void np_free(void* p) { free(p); }

struct NpMdRef {
    std::string url;
    std::string title;
};

struct NpMdCtx {
    std::map<std::string, NpMdRef> refs;
};

static bool np_md_is_blank(const std::string& s) {
    return s.find_first_not_of(" \t\r") == std::string::npos;
}

static int np_md_lead_spaces(const std::string& s) {
    int n = 0;
    while (n < (int)s.size() && s[n] == ' ') n++;
    return n;
}

static std::string np_md_ltrim(const std::string& s) {
    size_t p = s.find_first_not_of(" \t");
    return p == std::string::npos ? "" : s.substr(p);
}

static std::string np_md_rtrim(const std::string& s) {
    size_t p = s.find_last_not_of(" \t\r");
    return p == std::string::npos ? "" : s.substr(0, p + 1);
}

static std::string np_md_trim(const std::string& s) {
    return np_md_rtrim(np_md_ltrim(s));
}

static std::string np_md_lower_ascii(const std::string& s) {
    std::string r = s;
    for (char& c : r) c = (char)std::tolower((unsigned char)c);
    return r;
}

static bool np_md_is_alnum_ascii(unsigned char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9');
}

static bool np_md_is_punct_char(char c) {
    return strchr("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~", c) != nullptr && c != 0;
}

static std::string np_md_escape_html(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 16);
    for (unsigned char c : s) {
        if (c == '&') out += "&amp;";
        else if (c == '<') out += "&lt;";
        else if (c == '>') out += "&gt;";
        else if (c == '"') out += "&quot;";
        else out += (char)c;
    }
    return out;
}

static std::string np_md_escape_attr(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 16);
    for (unsigned char c : s) {
        if (c == '&') out += "&amp;";
        else if (c == '<') out += "&lt;";
        else if (c == '>') out += "&gt;";
        else if (c == '"') out += "&quot;";
        else if (c == '\'') out += "&#39;";
        else out += (char)c;
    }
    return out;
}

static std::string np_md_safe_url(const std::string& u) {
    std::string t = np_md_trim(u);
    std::string low = np_md_lower_ascii(t);
    if (low.rfind("javascript:", 0) == 0 || low.rfind("vbscript:", 0) == 0 ||
        low.rfind("data:text/html", 0) == 0) {
        return "#";
    }
    return t;
}

static size_t np_md_entity_len(const std::string& s, size_t i) {
    size_t n = s.size();
    if (i >= n || s[i] != '&') return 0;
    size_t j = i + 1;
    if (j < n && s[j] == '#') {
        j++;
        if (j < n && (s[j] == 'x' || s[j] == 'X')) {
            j++;
            size_t st = j;
            while (j < n && std::isxdigit((unsigned char)s[j])) j++;
            if (j > st && j < n && s[j] == ';') return j + 1 - i;
            return 0;
        }
        size_t st = j;
        while (j < n && std::isdigit((unsigned char)s[j])) j++;
        if (j > st && j < n && s[j] == ';') return j + 1 - i;
        return 0;
    }
    if (j < n && std::isalpha((unsigned char)s[j])) {
        j++;
        while (j < n && std::isalnum((unsigned char)s[j])) j++;
        if (j < n && s[j] == ';') return j + 1 - i;
    }
    return 0;
}

static bool np_md_find_code_span(const std::string& s, size_t i, size_t& end_after) {
    size_t n = s.size();
    if (i >= n || s[i] != '`') return false;
    size_t run = 0;
    while (i + run < n && s[i + run] == '`') run++;
    size_t j = i + run;
    while (j < n) {
        if (s[j] == '`') {
            size_t r = 0;
            while (j + r < n && s[j + r] == '`') r++;
            if (r == run) {
                end_after = j + r;
                return true;
            }
            j += r;
        } else {
            j++;
        }
    }
    return false;
}

static size_t np_md_find_bracket_close(const std::string& s, size_t open) {
    size_t n = s.size();
    size_t i = open + 1;
    int depth = 1;
    while (i < n) {
        if (s[i] == '\\' && i + 1 < n) { i += 2; continue; }
        if (s[i] == '`') {
            size_t e = 0;
            if (np_md_find_code_span(s, i, e)) { i = e; continue; }
        }
        if (s[i] == '[') depth++;
        else if (s[i] == ']') {
            depth--;
            if (depth == 0) return i;
        }
        i++;
    }
    return std::string::npos;
}

static std::string np_md_norm_label(const std::string& s) {
    std::string out;
    bool pending_space = false;
    for (unsigned char c : s) {
        if (c == ' ' || c == '\t' || c == '\n' || c == '\r') {
            if (!out.empty()) pending_space = true;
        } else {
            if (pending_space) { out += ' '; pending_space = false; }
            out += (char)std::tolower(c);
        }
    }
    return np_md_trim(out);
}

static std::string np_md_plain_label(const std::string& s) {
    std::string out;
    for (size_t i = 0; i < s.size();) {
        char c = s[i];
        if (c == '\\' && i + 1 < s.size()) { out += s[i + 1]; i += 2; continue; }
        if (c == '`' || c == '*' || c == '_' || c == '~' || c == '[' || c == ']') { i++; continue; }
        out += c;
        i++;
    }
    return out;
}

static size_t np_md_find_emph_close(const std::string& s, size_t from, char delim, int need) {
    size_t n = s.size();
    size_t j = from;
    while (j < n) {
        if (s[j] == '\\' && j + 1 < n) { j += 2; continue; }
        if (s[j] == '`') {
            size_t e = 0;
            if (np_md_find_code_span(s, j, e)) { j = e; continue; }
        }
        if (s[j] == delim) {
            size_t r = 0;
            while (j + r < n && s[j + r] == delim) r++;
            if (r >= (size_t)need) {
                size_t pos = std::string::npos;
                if (need == 2) pos = j + (r - 2);
                else if (need == 1) {
                    if (r == 1) pos = j;
                    else if (r >= 3) pos = j + (r - 1);
                } else if (need == 3) {
                    pos = j + (r - 3);
                }
                if (pos != std::string::npos && pos > from && !std::isspace((unsigned char)s[pos - 1])) {
                    if (delim == '_' && pos + (size_t)need < n && np_md_is_alnum_ascii((unsigned char)s[pos + need])) {
                        j += r;
                        continue;
                    }
                    return pos;
                }
            }
            j += r;
            continue;
        }
        j++;
    }
    return std::string::npos;
}

static bool np_md_parse_link_dest(const std::string& s, size_t lparen, size_t& rparen,
                                  std::string& dest, std::string& title) {
    size_t i = lparen + 1, n = s.size();
    while (i < n && (s[i] == ' ' || s[i] == '\t' || s[i] == '\n')) i++;
    dest.clear();
    title.clear();
    if (i < n && s[i] == '<') {
        i++;
        while (i < n && s[i] != '>') {
            if (s[i] == '\\' && i + 1 < n) { i++; dest += s[i++]; }
            else if (s[i] == '\n') return false;
            else dest += s[i++];
        }
        if (i >= n) return false;
        i++;
    } else {
        int depth = 0;
        while (i < n) {
            char c = s[i];
            if (c == '\\' && i + 1 < n) { dest += s[i + 1]; i += 2; continue; }
            if (c == '(') { depth++; dest += c; i++; continue; }
            if (c == ')') {
                if (depth == 0) break;
                depth--; dest += c; i++; continue;
            }
            if (c == ' ' || c == '\t' || c == '\n') break;
            dest += c;
            i++;
        }
    }
    while (i < n && (s[i] == ' ' || s[i] == '\t' || s[i] == '\n')) i++;
    if (i < n && (s[i] == '"' || s[i] == '\'' || s[i] == '(')) {
        char open = s[i];
        char close = open == '(' ? ')' : open;
        i++;
        while (i < n && s[i] != close) {
            if (s[i] == '\\' && i + 1 < n) { i++; title += s[i++]; }
            else title += s[i++];
        }
        if (i >= n) return false;
        i++;
        while (i < n && (s[i] == ' ' || s[i] == '\t' || s[i] == '\n')) i++;
    }
    if (i < n && s[i] == ')') {
        rparen = i;
        return true;
    }
    return false;
}

static std::string np_md_inline(const std::string& s, const NpMdCtx& ctx, int depth);

static bool np_md_try_link(const std::string& s, size_t bracket, bool image,
                           const NpMdCtx& ctx, int depth,
                           std::string& html, size_t& next_pos) {
    size_t rb = np_md_find_bracket_close(s, bracket);
    if (rb == std::string::npos) return false;
    std::string label = s.substr(bracket + 1, rb - bracket - 1);
    std::string dest, title;
    bool found = false;
    size_t after = rb + 1;
    if (after < s.size() && s[after] == '(') {
        size_t rp = 0;
        if (np_md_parse_link_dest(s, after, rp, dest, title)) {
            found = true;
            after = rp + 1;
        }
    }
    if (!found && after < s.size() && s[after] == '[') {
        size_t rb2 = s.find(']', after + 1);
        if (rb2 != std::string::npos && rb2 - after - 1 <= 200) {
            std::string ref = rb2 > after + 1 ? s.substr(after + 1, rb2 - after - 1) : label;
            auto it = ctx.refs.find(np_md_norm_label(ref));
            if (it != ctx.refs.end()) {
                dest = it->second.url;
                title = it->second.title;
                found = true;
                after = rb2 + 1;
            }
        }
    }
    if (!found) {
        auto it = ctx.refs.find(np_md_norm_label(label));
        if (it != ctx.refs.end()) {
            dest = it->second.url;
            title = it->second.title;
            found = true;
            after = rb + 1;
        }
    }
    if (!found) return false;
    dest = np_md_safe_url(dest);
    std::string title_attr = title.empty() ? "" : " title=\"" + np_md_escape_attr(title) + "\"";
    if (image) {
        std::string alt = np_md_plain_label(label);
        html = "<img src=\"" + np_md_escape_attr(dest) + "\" alt=\"" +
               np_md_escape_attr(alt) + "\"" + title_attr + " />";
    } else {
        std::string inner = np_md_inline(label, ctx, depth + 1);
        html = "<a href=\"" + np_md_escape_attr(dest) + "\"" + title_attr + ">" + inner + "</a>";
    }
    next_pos = after;
    return true;
}

static std::string np_md_inline(const std::string& s, const NpMdCtx& ctx, int depth) {
    if (depth > 24) return np_md_escape_html(s);
    std::string out;
    out.reserve(s.size() + 32);
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        if (c == '\\' && i + 1 < n) {
            char nx = s[i + 1];
            if (nx == '\n') { out += "<br>\n"; i += 2; continue; }
            if (np_md_is_punct_char(nx)) {
                out += np_md_escape_html(std::string(1, nx));
                i += 2;
                continue;
            }
        }
        if (c == '`') {
            size_t end_after = 0;
            if (np_md_find_code_span(s, i, end_after)) {
                size_t run = 0;
                while (i + run < n && s[i + run] == '`') run++;
                std::string code = s.substr(i + run, end_after - run - (i + run));
                for (char& ch : code) if (ch == '\n') ch = ' ';
                if (code.size() >= 2 && code.front() == ' ' && code.back() == ' ' &&
                    code.find_first_not_of(' ') != std::string::npos) {
                    code = code.substr(1, code.size() - 2);
                }
                out += "<code>" + np_md_escape_html(code) + "</code>";
                i = end_after;
                continue;
            }
            size_t run = 0;
            while (i + run < n && s[i + run] == '`') run++;
            out.append(s, i, run);
            i += run;
            continue;
        }
        if (c == '!' && i + 1 < n && s[i + 1] == '[') {
            std::string html;
            size_t next_pos = 0;
            if (np_md_try_link(s, i + 1, true, ctx, depth, html, next_pos)) {
                out += html;
                i = next_pos;
                continue;
            }
        }
        if (c == '[') {
            std::string html;
            size_t next_pos = 0;
            if (np_md_try_link(s, i, false, ctx, depth, html, next_pos)) {
                out += html;
                i = next_pos;
                continue;
            }
            out += '[';
            i++;
            continue;
        }
        if (c == '<') {
            size_t gt = s.find('>', i + 1);
            size_t nl = s.find('\n', i + 1);
            if (gt != std::string::npos && (nl == std::string::npos || gt < nl) && gt - i <= 2048) {
                std::string inside = s.substr(i + 1, gt - i - 1);
                std::string low = np_md_lower_ascii(inside);
                bool is_url = low.rfind("http://", 0) == 0 || low.rfind("https://", 0) == 0 ||
                              low.rfind("mailto:", 0) == 0;
                bool is_email = !is_url && inside.find('@') != std::string::npos &&
                                inside.find(' ') == std::string::npos &&
                                inside.find('\t') == std::string::npos;
                if (is_url || is_email) {
                    std::string href = is_email ? "mailto:" + inside : inside;
                    out += "<a href=\"" + np_md_escape_attr(href) + "\">" +
                           np_md_escape_html(inside) + "</a>";
                    i = gt + 1;
                    continue;
                }
                if (!inside.empty() &&
                    (std::isalpha((unsigned char)inside[0]) || inside[0] == '/' ||
                     inside[0] == '!' || inside[0] == '?')) {
                    out.append(s, i, gt + 1 - i);
                    i = gt + 1;
                    continue;
                }
            }
            out += "&lt;";
            i++;
            continue;
        }
        if (c == '~' && i + 1 < n && s[i + 1] == '~') {
            size_t close = std::string::npos;
            size_t j = i + 2;
            while (j + 1 < n) {
                if (s[j] == '\\' && j + 1 < n) { j += 2; continue; }
                if (s[j] == '~' && s[j + 1] == '~') { close = j; break; }
                j++;
            }
            if (close != std::string::npos && close > i + 2 &&
                !std::isspace((unsigned char)s[i + 2]) &&
                !std::isspace((unsigned char)s[close - 1])) {
                out += "<del>" + np_md_inline(s.substr(i + 2, close - i - 2), ctx, depth + 1) + "</del>";
                i = close + 2;
                continue;
            }
            out += "~~";
            i += 2;
            continue;
        }
        if (c == '*' || c == '_') {
            char d = (char)c;
            size_t run = 0;
            while (i + run < n && s[i + run] == d) run++;
            int use = run >= 3 ? 3 : (run == 2 ? 2 : 1);
            if (d == '_' && i > 0 && np_md_is_alnum_ascii((unsigned char)s[i - 1]) &&
                i + run < n && np_md_is_alnum_ascii((unsigned char)s[i + run])) {
                out.append(s, i, run);
                i += run;
                continue;
            }
            size_t close = np_md_find_emph_close(s, i + (size_t)use, d, use);
            if (close != std::string::npos && close > i + (size_t)use) {
                std::string inner = s.substr(i + (size_t)use, close - i - (size_t)use);
                if (!inner.empty() &&
                    !std::isspace((unsigned char)inner.front()) &&
                    !std::isspace((unsigned char)inner.back())) {
                    std::string ih = np_md_inline(inner, ctx, depth + 1);
                    if (use == 3) out += "<strong><em>" + ih + "</em></strong>";
                    else if (use == 2) out += "<strong>" + ih + "</strong>";
                    else out += "<em>" + ih + "</em>";
                    i = close + (size_t)use;
                    continue;
                }
            }
            out.append(s, i, run);
            i += run;
            continue;
        }
        if (c == '&') {
            size_t ent = np_md_entity_len(s, i);
            if (ent > 0) {
                out.append(s, i, ent);
                i += ent;
            } else {
                out += "&amp;";
                i++;
            }
            continue;
        }
        if (c == '\n') {
            size_t sp = 0;
            while (sp < out.size() && out[out.size() - 1 - sp] == ' ') sp++;
            if (sp >= 2) {
                out.erase(out.size() - sp);
                out += "<br>\n";
            } else {
                out += '\n';
            }
            i++;
            continue;
        }
        if (c == '<') { out += "&lt;"; i++; continue; }
        if (c == '>') { out += "&gt;"; i++; continue; }
        if (c == '"') { out += "&quot;"; i++; continue; }
        out += (char)c;
        i++;
    }
    return out;
}

static std::vector<std::string> np_md_normalize_lines(const std::string& text) {
    std::string s = text;
    if (s.size() >= 3 && (unsigned char)s[0] == 0xEF && (unsigned char)s[1] == 0xBB &&
        (unsigned char)s[2] == 0xBF) {
        s.erase(0, 3);
    }
    std::string norm;
    norm.reserve(s.size());
    for (size_t i = 0; i < s.size(); i++) {
        if (s[i] == '\r') {
            norm += '\n';
            if (i + 1 < s.size() && s[i + 1] == '\n') i++;
        } else {
            norm += s[i];
        }
    }
    std::vector<std::string> lines;
    size_t pos = 0;
    while (pos < norm.size()) {
        size_t nl = norm.find('\n', pos);
        size_t len = (nl == std::string::npos ? norm.size() : nl) - pos;
        std::string line = norm.substr(pos, len);
        std::string pre;
        int col = 0;
        size_t k = 0;
        while (k < line.size() && (line[k] == ' ' || line[k] == '\t')) {
            if (line[k] == '\t') {
                int add = 4 - (col % 4);
                pre.append((size_t)add, ' ');
                col += add;
            } else {
                pre += ' ';
                col++;
            }
            k++;
        }
        lines.push_back(pre + line.substr(k));
        if (nl == std::string::npos) break;
        pos = nl + 1;
    }
    return lines;
}

static bool np_md_parse_fence(const std::string& line, char& ch, int& len, std::string& info) {
    int ind = np_md_lead_spaces(line);
    if (ind > 3) return false;
    size_t i = (size_t)ind;
    if (i >= line.size()) return false;
    char c = line[i];
    if (c != '`' && c != '~') return false;
    size_t j = i;
    while (j < line.size() && line[j] == c) j++;
    int n = (int)(j - i);
    if (n < 3) return false;
    ch = c;
    len = n;
    info = np_md_trim(line.substr(j));
    if (c == '`' && info.find('`') != std::string::npos) return false;
    return true;
}

static bool np_md_is_fence_close(const std::string& line, char ch, int len) {
    int ind = np_md_lead_spaces(line);
    if (ind > 3) return false;
    size_t i = (size_t)ind;
    int n = 0;
    while (i < line.size() && line[i] == ch) { i++; n++; }
    if (n < len) return false;
    while (i < line.size()) {
        if (line[i] != ' ' && line[i] != '\t' && line[i] != '\r') return false;
        i++;
    }
    return true;
}

static bool np_md_parse_atx(const std::string& line, int& level, std::string& content) {
    int ind = np_md_lead_spaces(line);
    if (ind > 3) return false;
    size_t i = (size_t)ind;
    int lv = 0;
    while (i < line.size() && line[i] == '#') { lv++; i++; }
    if (lv < 1 || lv > 6) return false;
    if (i < line.size() && line[i] != ' ' && line[i] != '\t') return false;
    while (i < line.size() && (line[i] == ' ' || line[i] == '\t')) i++;
    std::string c = np_md_rtrim(line.substr(i));
    size_t e = c.size();
    while (e > 0 && c[e - 1] == '#') e--;
    if (e == 0) c.clear();
    else if (e < c.size() && (c[e - 1] == ' ' || c[e - 1] == '\t')) c = np_md_rtrim(c.substr(0, e));
    level = lv;
    content = c;
    return true;
}

static bool np_md_is_hr(const std::string& line) {
    int ind = np_md_lead_spaces(line);
    if (ind > 3) return false;
    char ch = 0;
    int count = 0;
    for (size_t i = (size_t)ind; i < line.size(); i++) {
        char c = line[i];
        if (c == ' ' || c == '\t' || c == '\r') continue;
        if (ch == 0) {
            if (c != '*' && c != '-' && c != '_') return false;
            ch = c;
        } else if (c != ch) {
            return false;
        }
        count++;
    }
    return ch != 0 && count >= 3;
}

static bool np_md_is_setext(const std::string& line, int& level) {
    int ind = np_md_lead_spaces(line);
    if (ind > 3) return false;
    size_t i = (size_t)ind;
    if (i >= line.size()) return false;
    char c = line[i];
    if (c != '=' && c != '-') return false;
    size_t j = i;
    while (j < line.size() && line[j] == c) j++;
    size_t k = j;
    while (k < line.size() && (line[k] == ' ' || line[k] == '\t' || line[k] == '\r')) k++;
    if (k != line.size() || j - i < 1) return false;
    level = (c == '=') ? 1 : 2;
    return true;
}

static bool np_md_parse_list_marker(const std::string& line, int& indent, bool& ordered,
                                    int& start_num, char& delim, size_t& content_pos,
                                    int& content_indent) {
    indent = np_md_lead_spaces(line);
    if (indent > 3) return false;
    size_t i = (size_t)indent;
    if (i >= line.size()) return false;
    char c = line[i];
    if (c == '-' || c == '*' || c == '+') {
        if (i + 1 < line.size() && line[i + 1] != ' ' && line[i + 1] != '\t') return false;
        ordered = false;
        start_num = 1;
        delim = c;
        size_t after = i + 1;
        size_t sp = 0;
        while (after + sp < line.size() && (line[after + sp] == ' ' || line[after + sp] == '\t')) sp++;
        content_pos = after + sp;
        content_indent = (int)content_pos;
        return true;
    }
    if (std::isdigit((unsigned char)c)) {
        size_t j = i;
        int digits = 0;
        while (j < line.size() && std::isdigit((unsigned char)line[j]) && digits < 9) { j++; digits++; }
        if (digits == 0 || digits > 9 || j >= line.size()) return false;
        if (line[j] != '.' && line[j] != ')') return false;
        if (j + 1 < line.size() && line[j + 1] != ' ' && line[j + 1] != '\t') return false;
        int num = 0;
        for (size_t k = i; k < j; k++) num = num * 10 + (line[k] - '0');
        ordered = true;
        start_num = num;
        delim = line[j];
        size_t after = j + 1;
        size_t sp = 0;
        while (after + sp < line.size() && (line[after + sp] == ' ' || line[after + sp] == '\t')) sp++;
        content_pos = after + sp;
        content_indent = (int)content_pos;
        return true;
    }
    return false;
}

static bool np_md_has_pipe(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        if (s[i] == '\\' && i + 1 < s.size()) { i += 2; continue; }
        if (s[i] == '`') {
            size_t e = 0;
            if (np_md_find_code_span(s, i, e)) { i = e; continue; }
        }
        if (s[i] == '|') return true;
        i++;
    }
    return false;
}

static std::vector<std::string> np_md_split_table_row(const std::string& line) {
    std::string s = np_md_trim(line);
    if (!s.empty() && s.front() == '|') s.erase(0, 1);
    if (!s.empty() && s.back() == '|' && !(s.size() >= 2 && s[s.size() - 2] == '\\')) s.pop_back();
    std::vector<std::string> cells;
    std::string cur;
    for (size_t i = 0; i < s.size();) {
        char c = s[i];
        if (c == '\\' && i + 1 < s.size()) {
            cur += c;
            cur += s[i + 1];
            i += 2;
            continue;
        }
        if (c == '`') {
            size_t run = 0;
            while (i + run < s.size() && s[i + run] == '`') run++;
            std::string ticks(run, '`');
            size_t close = s.find(ticks, i + run);
            if (close != std::string::npos) {
                cur += s.substr(i, close + run - i);
                i = close + run;
                continue;
            }
            cur.append(s, i, run);
            i += run;
            continue;
        }
        if (c == '|') {
            cells.push_back(np_md_trim(cur));
            cur.clear();
            i++;
            continue;
        }
        cur += c;
        i++;
    }
    cells.push_back(np_md_trim(cur));
    return cells;
}

static bool np_md_table_delim(const std::string& line, std::vector<int>& aligns) {
    aligns.clear();
    if (!np_md_has_pipe(line)) return false;
    if (np_md_lead_spaces(line) > 3) return false;
    auto cells = np_md_split_table_row(line);
    if (cells.empty()) return false;
    for (auto& raw : cells) {
        std::string c = np_md_trim(raw);
        if (c.empty()) return false;
        bool left = false, right = false;
        size_t a = 0, b = c.size();
        if (c[a] == ':') { left = true; a++; }
        if (b > a && c[b - 1] == ':') { right = true; b--; }
        if (b <= a) return false;
        for (size_t k = a; k < b; k++) if (c[k] != '-') return false;
        aligns.push_back(left && right ? 2 : (left ? 1 : (right ? 3 : 0)));
    }
    return true;
}

static bool np_md_is_table_start(const std::vector<std::string>& lines, size_t idx) {
    if (idx + 1 >= lines.size()) return false;
    if (np_md_lead_spaces(lines[idx]) > 3) return false;
    if (!np_md_has_pipe(lines[idx])) return false;
    std::vector<int> aligns;
    if (!np_md_table_delim(lines[idx + 1], aligns)) return false;
    auto hdr = np_md_split_table_row(lines[idx]);
    return !hdr.empty() && hdr.size() == aligns.size();
}

static bool np_md_is_html_block_start(const std::string& line) {
    int ind = np_md_lead_spaces(line);
    if (ind > 3) return false;
    std::string t = np_md_ltrim(line);
    if (t.size() < 2 || t[0] != '<') return false;
    std::string low = np_md_lower_ascii(t);
    if (low.rfind("<!--", 0) == 0 || low.rfind("<!doctype", 0) == 0 || low.rfind("<?", 0) == 0) return true;
    if (low.rfind("<http://", 0) == 0 || low.rfind("<https://", 0) == 0 ||
        low.rfind("<mailto:", 0) == 0) return false;
    char c = t[1];
    if (!(std::isalpha((unsigned char)c) || c == '/')) return false;
    size_t j = 1;
    if (t[j] == '/') j++;
    size_t st = j;
    while (j < t.size() && (std::isalnum((unsigned char)t[j]) || t[j] == '-')) j++;
    std::string tag = np_md_lower_ascii(t.substr(st, j - st));
    static const std::unordered_set<std::string> block_tags = {
        "address", "article", "aside", "blockquote", "canvas", "dd", "details", "div",
        "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2",
        "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre",
        "script", "section", "style", "summary", "table", "tbody", "td", "tfoot", "th",
        "thead", "tr", "ul", "video", "audio", "iframe", "svg"
    };
    return block_tags.count(tag) > 0;
}

static bool np_md_is_bq_line(const std::string& line) {
    int ind = np_md_lead_spaces(line);
    return ind <= 3 && ind < (int)line.size() && line[ind] == '>';
}

static std::string np_md_strip_bq(const std::string& line) {
    int ind = np_md_lead_spaces(line);
    size_t i = (size_t)ind + 1;
    if (i < line.size() && line[i] == ' ') i++;
    return i <= line.size() ? line.substr(i) : "";
}

static std::string np_md_join_lines(const std::vector<std::string>& lines, size_t a, size_t b,
                                    const char* sep) {
    std::string out;
    for (size_t i = a; i < b; i++) {
        if (i > a) out += sep;
        out += lines[i];
    }
    return out;
}

static bool np_md_line_starts_block(const std::string& line, const std::vector<std::string>& lines, size_t idx) {
    if (np_md_is_blank(line)) return true;
    int ind = np_md_lead_spaces(line);
    if (ind >= 4) return false;
    char fc; int fl; std::string info;
    if (np_md_parse_fence(line, fc, fl, info)) return true;
    int lv; std::string content;
    if (np_md_parse_atx(line, lv, content)) return true;
    if (np_md_is_hr(line)) return true;
    if (np_md_is_bq_line(line)) return true;
    int li, sn, ci; bool o; char d; size_t cp;
    if (np_md_parse_list_marker(line, li, o, sn, d, cp, ci)) return true;
    if (np_md_is_html_block_start(line)) return true;
    if (np_md_is_table_start(lines, idx)) return true;
    return false;
}

static void np_md_extract_refs(std::vector<std::string>& lines, NpMdCtx& ctx) {
    bool in_fence = false;
    char fch = 0;
    int flen = 0;
    for (size_t i = 0; i < lines.size(); i++) {
        std::string& line = lines[i];
        if (!in_fence) {
            char ch; int len; std::string info;
            if (np_md_parse_fence(line, ch, len, info)) {
                in_fence = true;
                fch = ch;
                flen = len;
                continue;
            }
        } else {
            if (np_md_is_fence_close(line, fch, flen)) in_fence = false;
            continue;
        }
        if (np_md_lead_spaces(line) > 3) continue;
        std::string t = np_md_ltrim(line);
        if (t.empty() || t[0] != '[') continue;
        size_t rb = t.find("]:");
        if (rb == std::string::npos || rb <= 1) continue;
        std::string label = t.substr(1, rb - 1);
        if (label.find('[') != std::string::npos) continue;
        std::string rest = np_md_trim(t.substr(rb + 2));
        if (rest.empty()) continue;
        std::string dest, title;
        size_t k = 0;
        if (rest[0] == '<') {
            k = 1;
            while (k < rest.size() && rest[k] != '>') dest += rest[k++];
            if (k < rest.size()) k++;
        } else {
            while (k < rest.size() && rest[k] != ' ' && rest[k] != '\t') dest += rest[k++];
        }
        std::string tail = np_md_trim(rest.substr(k));
        if (tail.size() >= 2 &&
            ((tail.front() == '"' && tail.back() == '"') ||
             (tail.front() == '\'' && tail.back() == '\'') ||
             (tail.front() == '(' && tail.back() == ')'))) {
            title = tail.substr(1, tail.size() - 2);
        }
        std::string key = np_md_norm_label(label);
        if (!key.empty() && !dest.empty() && ctx.refs.find(key) == ctx.refs.end()) {
            ctx.refs[key] = {dest, title};
            line.clear();
        }
    }
}

static std::string np_md_render_blocks(const std::vector<std::string>& lines, size_t start,
                                       size_t end, const NpMdCtx& ctx, int depth);

static std::string np_md_attr_align(int align) {
    if (align == 1) return " align=\"left\"";
    if (align == 2) return " align=\"center\"";
    if (align == 3) return " align=\"right\"";
    return "";
}

static std::string np_md_render_list_item(std::vector<std::string> item_lines,
                                          const NpMdCtx& ctx, int depth,
                                          bool& is_task, bool& task_checked) {
    is_task = false;
    task_checked = false;
    bool had_blank = false;
    for (const auto& ln : item_lines) if (np_md_is_blank(ln)) had_blank = true;
    if (!item_lines.empty()) {
        std::string& first = item_lines[0];
        if (first.size() >= 3 && first[0] == '[' &&
            (first[1] == ' ' || first[1] == 'x' || first[1] == 'X') && first[2] == ']' &&
            (first.size() == 3 || first[3] == ' ' || first[3] == '\t')) {
            is_task = true;
            task_checked = (first[1] == 'x' || first[1] == 'X');
            first = first.size() > 3 ? np_md_ltrim(first.substr(3)) : "";
        }
    }
    std::string inner = np_md_render_blocks(item_lines, 0, item_lines.size(), ctx, depth + 1);
    if (!had_blank && inner.compare(0, 3, "<p>") == 0) {
        size_t close = inner.find("</p>");
        if (close != std::string::npos) {
            std::string after = inner.substr(close + 4);
            if (!after.empty() && after[0] == '\n') after.erase(0, 1);
            bool block_after = after.empty() ||
                after.rfind("<ul", 0) == 0 || after.rfind("<ol", 0) == 0 ||
                after.rfind("<pre", 0) == 0 || after.rfind("<blockquote", 0) == 0 ||
                after.rfind("<table", 0) == 0 || after.rfind("<h", 0) == 0;
            if (block_after) {
                inner = inner.substr(3, close - 3);
                if (!after.empty()) inner += "\n" + after;
            }
        }
    }
    while (!inner.empty() && inner.back() == '\n') inner.pop_back();
    return inner;
}

static std::string np_md_render_blocks(const std::vector<std::string>& lines, size_t start,
                                       size_t end, const NpMdCtx& ctx, int depth) {
    if (depth > 32) return np_md_escape_html(np_md_join_lines(lines, start, end, "\n"));
    std::string out;
    size_t i = start;
    while (i < end) {
        const std::string& line = lines[i];
        if (np_md_is_blank(line)) { i++; continue; }

        char fch; int flen; std::string finfo;
        if (np_md_parse_fence(line, fch, flen, finfo)) {
            size_t j = i + 1;
            std::vector<std::string> code;
            while (j < end && !np_md_is_fence_close(lines[j], fch, flen)) {
                code.push_back(lines[j]);
                j++;
            }
            if (j < end) j++;
            std::string lang;
            if (!finfo.empty()) {
                size_t sp = finfo.find_first_of(" \t");
                lang = sp == std::string::npos ? finfo : finfo.substr(0, sp);
            }
            out += "<pre><code";
            if (!lang.empty()) out += " class=\"language-" + np_md_escape_attr(lang) + "\"";
            out += ">";
            out += np_md_escape_html(np_md_join_lines(code, 0, code.size(), "\n"));
            if (!code.empty()) out += "\n";
            out += "</code></pre>\n";
            i = j;
            continue;
        }

        int level = 0;
        std::string hcontent;
        if (np_md_parse_atx(line, level, hcontent)) {
            std::string tag = "h" + std::to_string(level);
            out += "<" + tag + ">" + np_md_inline(hcontent, ctx, depth + 1) + "</" + tag + ">\n";
            i++;
            continue;
        }

        if (np_md_is_hr(line)) {
            out += "<hr>\n";
            i++;
            continue;
        }

        if (np_md_is_bq_line(line)) {
            std::vector<std::string> inner;
            size_t j = i;
            while (j < end) {
                if (np_md_is_bq_line(lines[j])) {
                    inner.push_back(np_md_strip_bq(lines[j]));
                    j++;
                } else if (np_md_is_blank(lines[j])) {
                    size_t nk = j + 1;
                    while (nk < end && np_md_is_blank(lines[nk])) nk++;
                    if (nk < end && np_md_is_bq_line(lines[nk])) {
                        inner.push_back("");
                        j++;
                    } else {
                        break;
                    }
                } else {
                    break;
                }
            }
            out += "<blockquote>\n";
            out += np_md_render_blocks(inner, 0, inner.size(), ctx, depth + 1);
            out += "</blockquote>\n";
            i = j;
            continue;
        }

        std::vector<int> aligns;
        if (i + 1 < end && np_md_has_pipe(line) && np_md_lead_spaces(line) <= 3 &&
            np_md_table_delim(lines[i + 1], aligns)) {
            auto hdr = np_md_split_table_row(line);
            if (!hdr.empty() && hdr.size() == aligns.size()) {
                size_t cols = hdr.size();
                size_t j = i + 2;
                std::vector<std::vector<std::string>> rows;
                while (j < end && !np_md_is_blank(lines[j]) && !np_md_line_starts_block(lines[j], lines, j)) {
                    if (!np_md_has_pipe(lines[j])) break;
                    auto cells = np_md_split_table_row(lines[j]);
                    cells.resize(cols);
                    rows.push_back(cells);
                    j++;
                }
                out += "<table>\n<thead>\n<tr>\n";
                for (size_t c = 0; c < cols; c++) {
                    out += "<th" + np_md_attr_align(aligns[c]) + ">" +
                           np_md_inline(hdr[c], ctx, depth + 1) + "</th>\n";
                }
                out += "</tr>\n</thead>\n";
                if (!rows.empty()) {
                    out += "<tbody>\n";
                    for (const auto& row : rows) {
                        out += "<tr>\n";
                        for (size_t c = 0; c < cols; c++) {
                            out += "<td" + np_md_attr_align(aligns[c]) + ">" +
                                   np_md_inline(row[c], ctx, depth + 1) + "</td>\n";
                        }
                        out += "</tr>\n";
                    }
                    out += "</tbody>\n";
                }
                out += "</table>\n";
                i = j;
                continue;
            }
        }

        int base_ind = 0;
        bool ordered = false;
        int start_num = 1;
        char delim = 0;
        size_t content_pos = 0;
        int content_indent = 0;
        if (np_md_parse_list_marker(line, base_ind, ordered, start_num, delim, content_pos, content_indent)) {
            std::string tag = ordered ? "ol" : "ul";
            out += "<" + tag;
            if (ordered && start_num != 1) out += " start=\"" + std::to_string(start_num) + "\"";
            out += ">\n";
            size_t j = i;
            while (j < end) {
                int m_ind, m_start, m_cind;
                bool m_ord;
                char m_delim;
                size_t m_cpos;
                if (!np_md_parse_list_marker(lines[j], m_ind, m_ord, m_start, m_delim, m_cpos, m_cind)) break;
                if (m_ind != base_ind || m_ord != ordered || m_delim != delim) break;
                std::vector<std::string> item_lines;
                item_lines.push_back(lines[j].substr(m_cpos));
                int m_content_indent = m_cind;
                size_t k = j + 1;
                while (k < end) {
                    const std::string& ln = lines[k];
                    if (np_md_is_blank(ln)) {
                        size_t nk = k + 1;
                        while (nk < end && np_md_is_blank(lines[nk])) nk++;
                        if (nk >= end) break;
                        int nind = np_md_lead_spaces(lines[nk]);
                        if (nind >= m_content_indent) {
                            item_lines.push_back("");
                            k++;
                            continue;
                        }
                        break;
                    }
                    int lind = np_md_lead_spaces(ln);
                    if (lind == base_ind) {
                        int n_ind, n_start, n_cind;
                        bool n_ord;
                        char n_delim;
                        size_t n_cpos;
                        bool same_list = np_md_parse_list_marker(ln, n_ind, n_ord, n_start, n_delim, n_cpos, n_cind) &&
                                         n_ind == base_ind && n_ord == ordered && n_delim == delim;
                        if (same_list) break;
                        if (np_md_line_starts_block(ln, lines, k)) break;
                        item_lines.push_back(np_md_ltrim(ln));
                        k++;
                        continue;
                    }
                    if (lind > base_ind) {
                        size_t cut = (size_t)std::min(lind, m_content_indent);
                        item_lines.push_back(ln.substr(std::min(cut, ln.size())));
                        k++;
                        continue;
                    }
                    break;
                }
                bool is_task = false, task_checked = false;
                std::string inner = np_md_render_list_item(item_lines, ctx, depth, is_task, task_checked);
                out += "<li";
                if (is_task) out += " class=\"task-list-item\"";
                out += ">";
                if (is_task) {
                    out += std::string("<input type=\"checkbox\" disabled") +
                           (task_checked ? " checked" : "") + "> ";
                }
                out += inner;
                out += "</li>\n";
                j = k;
            }
            out += "</" + tag + ">\n";
            i = j;
            continue;
        }

        if (np_md_lead_spaces(line) >= 4) {
            size_t j = i;
            std::vector<std::string> code;
            while (j < end) {
                if (np_md_is_blank(lines[j])) {
                    size_t nk = j + 1;
                    while (nk < end && np_md_is_blank(lines[nk])) nk++;
                    if (nk < end && np_md_lead_spaces(lines[nk]) >= 4) {
                        code.push_back("");
                        j++;
                        continue;
                    }
                    break;
                }
                if (np_md_lead_spaces(lines[j]) >= 4) {
                    code.push_back(lines[j].substr(4));
                    j++;
                } else {
                    break;
                }
            }
            out += "<pre><code>";
            out += np_md_escape_html(np_md_join_lines(code, 0, code.size(), "\n"));
            if (!code.empty()) out += "\n";
            out += "</code></pre>\n";
            i = j;
            continue;
        }

        if (np_md_is_html_block_start(line)) {
            size_t j = i;
            std::vector<std::string> block;
            bool comment = np_md_ltrim(line).rfind("<!--", 0) == 0;
            if (comment) {
                while (j < end) {
                    block.push_back(lines[j]);
                    bool done = lines[j].find("-->") != std::string::npos;
                    j++;
                    if (done) break;
                }
            } else {
                while (j < end && !np_md_is_blank(lines[j])) {
                    block.push_back(lines[j]);
                    j++;
                }
            }
            out += np_md_join_lines(block, 0, block.size(), "\n");
            out += "\n";
            i = j;
            continue;
        }

        std::vector<std::string> para;
        int setext = 0;
        size_t j = i;
        while (j < end) {
            if (np_md_is_blank(lines[j])) break;
            int sl = 0;
            if (!para.empty() && np_md_is_setext(lines[j], sl)) {
                setext = sl;
                j++;
                break;
            }
            if (!para.empty() && np_md_line_starts_block(lines[j], lines, j)) break;
            para.push_back(np_md_ltrim(lines[j]));
            j++;
        }
        std::string joined = np_md_join_lines(para, 0, para.size(), "\n");
        if (setext > 0) {
            std::string tag = setext == 1 ? "h1" : "h2";
            out += "<" + tag + ">" + np_md_inline(joined, ctx, depth + 1) + "</" + tag + ">\n";
        } else {
            out += "<p>" + np_md_inline(joined, ctx, depth + 1) + "</p>\n";
        }
        i = j;
    }
    return out;
}

EXPORT char* np_markdown_to_html(const char* text, int* out_len) {
    if (out_len) *out_len = 0;
    if (!text) return nullptr;
    std::vector<std::string> lines = np_md_normalize_lines(text);
    NpMdCtx ctx;
    np_md_extract_refs(lines, ctx);
    std::string html = np_md_render_blocks(lines, 0, lines.size(), ctx, 0);
    return dup_string(html, out_len);
}
