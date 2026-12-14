#include <string>
#include <vector>
#include <regex>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <cctype>
#include <fstream>
#include <iostream>
#include <filesystem>
#include <unordered_set>
#ifdef _WIN32
#  define EXPORT extern "C" __declspec(dllexport)
#  include <windows.h>
#else
#  define EXPORT extern "C" __attribute__((visibility("default")))
#endif
static size_t utf8_len(unsigned char c) {
    if (c < 0x80) return 1;
    if ((c & 0xE0) == 0xC0) return 2;
    if ((c & 0xF0) == 0xE0) return 3;
    if ((c & 0xF8) == 0xF0) return 4;
    return 1;
}
static std::string regex_escape(const std::string& s) {
    std::string out; out.reserve(s.size() * 2);
    for (char c : s) {
        if (strchr(".^$|()[]{}*+?\\", c) && c) out += '\\';
        out += c;
    }
    return out;
}
static bool is_valid_utf8(const std::string& str) {
    int c, i, ix, n, j;
    for (i = 0, ix = (int)str.length(); i < ix; i++) {
        c = (unsigned char)str[i];
        if (c <= 0x7f) n = 0;
        else if ((c & 0xE0) == 0xC0) { n = 1; c &= 0x1F; }
        else if ((c & 0xF0) == 0xE0) { n = 2; c &= 0x0F; }
        else if ((c & 0xF8) == 0xF0) { n = 3; c &= 0x07; }
        else return false;
        if (i + n >= ix) return false;
        for (j = 0; j < n; j++) {
            i++;
            if (((unsigned char)str[i] & 0xC0) != 0x80) return false;
            c = (c << 6) | ((unsigned char)str[i] & 0x3F);
        }
        if (c > 0x10FFFF || (c >= 0xD800 && c <= 0xDFFF)) return false;
    }
    return true;
}
static std::vector<int> build_char_index(const std::string& s) {
    std::vector<int> idx(s.size() + 1);
    int cc = 0;
    for (size_t k = 0; k < s.size(); k++) {
        idx[k] = cc;
        if (((unsigned char)s[k] & 0xC0) != 0x80) cc++;
    }
    idx[s.size()] = cc;
    return idx;
}
static std::string utf16_to_utf8(const std::string& utf16, bool is_le) {
#ifdef _WIN32
    if (utf16.empty()) return "";
    int wlen = (int)(utf16.size() / 2);
    if (wlen <= 0) return "";
    std::wstring wstr(wlen, 0);
    memcpy(&wstr[0], utf16.data(), (size_t)wlen * sizeof(wchar_t));
    if (!is_le) {
        for (auto& wc : wstr) wc = (wchar_t)(((wc & 0xFF) << 8) | ((wc >> 8) & 0xFF));
    }
    int len = WideCharToMultiByte(CP_UTF8, 0, wstr.c_str(), wlen, NULL, 0, NULL, NULL);
    if (len <= 0) return "";
    std::string utf8(len, 0);
    WideCharToMultiByte(CP_UTF8, 0, wstr.c_str(), wlen, &utf8[0], len, NULL, NULL);
    return utf8;
#else
    (void)is_le;
    return utf16;
#endif
}
static std::string ansi_to_utf8(const std::string& ansi) {
#ifdef _WIN32
    if (ansi.empty()) return "";
    int wlen = MultiByteToWideChar(CP_ACP, 0, ansi.c_str(), (int)ansi.length(), NULL, 0);
    if (wlen <= 0) return "";
    std::wstring wstr(wlen, 0);
    MultiByteToWideChar(CP_ACP, 0, ansi.c_str(), (int)ansi.length(), &wstr[0], wlen);
    int len = WideCharToMultiByte(CP_UTF8, 0, wstr.c_str(), wlen, NULL, 0, NULL, NULL);
    if (len <= 0) return "";
    std::string utf8(len, 0);
    WideCharToMultiByte(CP_UTF8, 0, wstr.c_str(), wlen, &utf8[0], len, NULL, NULL);
    return utf8;
#else
    return ansi;
#endif
}
EXPORT char* np_read_file(const char* path, int* out_enc_id, int* out_line_ending, int* out_len) {
    *out_enc_id = 0; *out_line_ending = 0; *out_len = 0;
    if (!path) return nullptr;
    std::ifstream file;
#ifdef _WIN32
    try {
        file.open(std::filesystem::u8path(path), std::ios::binary | std::ios::ate);
    } catch (...) { return nullptr; }
#else
    file.open(path, std::ios::binary | std::ios::ate);
#endif
    if (!file) return nullptr;
    std::streamsize size = file.tellg();
    if (size < 0) return nullptr;
    file.seekg(0, std::ios::beg);
    std::string raw;
    try {
        raw.resize((size_t)size);
        if (size > 0 && !file.read(&raw[0], size)) return nullptr;
    } catch (const std::bad_alloc&) {
        return nullptr;
    }
    if (raw.empty()) {
        char* r = (char*)malloc(1);
        if (!r) return nullptr;
        r[0] = '\0';
        return r;
    }
    if (raw.find("\r\n") != std::string::npos) *out_line_ending = 1;
    int enc_id = 0;
    std::string content = raw;
    if (raw.size() >= 3 && (unsigned char)raw[0] == 0xEF && (unsigned char)raw[1] == 0xBB && (unsigned char)raw[2] == 0xBF) {
        enc_id = 3;
        content = raw.substr(3);
    } else if (raw.size() >= 2 && (unsigned char)raw[0] == 0xFF && (unsigned char)raw[1] == 0xFE) {
        enc_id = 2;
        content = utf16_to_utf8(raw.substr(2), true);
    } else if (raw.size() >= 2 && (unsigned char)raw[0] == 0xFE && (unsigned char)raw[1] == 0xFF) {
        enc_id = 2;
        content = utf16_to_utf8(raw.substr(2), false);
    } else {
        if (is_valid_utf8(raw)) {
            enc_id = 0;
            content = raw;
        } else {
            enc_id = 1;
            content = ansi_to_utf8(raw);
        }
    }
    *out_enc_id = enc_id;
    *out_len = (int)content.size();
    char* result = (char*)malloc(content.size() + 1);
    if (!result) { *out_len = 0; return nullptr; }
    memcpy(result, content.data(), content.size());
    result[content.size()] = '\0';
    return result;
}
static const char* CPP_KWS[] = {
    "alignas","alignof","and","and_eq","asm","auto","bitand","bitor","bool","break",
    "case","catch","char","char8_t","char16_t","char32_t","class","compl","concept",
    "const","consteval","constexpr","const_cast","continue","co_await","co_return","co_yield",
    "decltype","default","delete","do","double","dynamic_cast","else","enum","explicit",
    "export","extern","false","float","for","friend","goto","if","inline","int","long",
    "mutable","namespace","new","noexcept","not","not_eq","nullptr","operator","or","or_eq",
    "private","protected","public","register","reinterpret_cast","requires","return","short",
    "signed","sizeof","static","static_assert","static_cast","struct","switch","template","this",
    "thread_local","throw","true","try","typedef","typeid","typename","union","unsigned","using",
    "virtual","void","volatile","wchar_t","while","xor","xor_eq"
};
EXPORT int* np_cpp_highlight(const char* text, int* out_count) {
    *out_count = 0;
    if (!text) return nullptr;
    std::string src(text);
    if (src.size() > 8 * 1024 * 1024) return nullptr;
    if (src.empty()) return nullptr;
    std::vector<int> tags(src.size(), -1);
    auto apply = [&](const std::regex& re, int id, bool only_unmarked = false) {
        try {
            for (auto it = std::sregex_iterator(src.begin(), src.end(), re);
                 it != std::sregex_iterator(); ++it) {
                if (it->length() == 0) continue;
                size_t s = (size_t)it->position();
                size_t n = (size_t)it->length();
                for (size_t k = 0; k < n; k++) {
                    if (!only_unmarked || tags[s + k] == -1)
                        tags[s + k] = id;
                }
            }
        } catch (...) {}
    };
    try {
        apply(std::regex(R"re("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')re"), 5);
        apply(std::regex(R"(/\*[\s\S]*?\*/)"), 4, true);
        apply(std::regex(R"(//[^\n]*)"), 4, true);
        apply(std::regex(R"(\b(std::[A-Za-z_]\w*|int|float|double|char|void|bool|long|short|size_t)\b)"), 1, true);
        std::string kw_pat = "\\b(";
        for (size_t i = 0; i < sizeof(CPP_KWS) / sizeof(CPP_KWS[0]); ++i) {
            if (i) kw_pat += "|";
            kw_pat += CPP_KWS[i];
        }
        kw_pat += ")\\b";
        apply(std::regex(kw_pat), 0, true);
        apply(std::regex(R"(\b(0[xX][0-9a-fA-F]+|0[bB][01]+|[0-9]+\.?[0-9]*f?)\b)"), 2, true);
    } catch (...) { return nullptr; }
    {
        size_t pos = 0;
        while (pos <= src.size()) {
            size_t e = src.find('\n', pos);
            if (e == std::string::npos) e = src.size();
            size_t i = pos;
            while (i < e && (src[i] == ' ' || src[i] == '\t')) i++;
            if (i < e && src[i] == '#') {
                size_t j = i + 1;
                while (j < e && (std::isalnum((unsigned char)src[j]) || src[j] == '_')) j++;
                if (j > i + 1)
                    for (size_t k = i; k < j; k++)
                        if (tags[k] == -1) tags[k] = 3;
            }
            if (e >= src.size()) break;
            pos = e + 1;
        }
    }
    std::vector<int> idx = build_char_index(src);
    std::vector<int> out;
    size_t i = 0;
    while (i < src.size()) {
        if (tags[i] == -1) { i++; continue; }
        int tid = tags[i];
        size_t j = i;
        while (j < src.size() && tags[j] == tid) j++;
        out.push_back(idx[i]);
        out.push_back(idx[j]);
        out.push_back(tid);
        i = j;
    }
    if (out.empty()) return nullptr;
    *out_count = (int)out.size();
    int* r = (int*)malloc(out.size() * sizeof(int));
    if (!r) { *out_count = 0; return nullptr; }
    memcpy(r, out.data(), out.size() * sizeof(int));
    return r;
}
EXPORT int* np_find_all(const char* text, const char* pattern, int use_regex, int match_case, int* out_count) {
    *out_count = 0;
    if (!text || !pattern || !*pattern) return nullptr;
    std::string src(text), pat(pattern);
    if (src.size() > 8 * 1024 * 1024) return nullptr;
    std::string final_pat = use_regex ? pat : regex_escape(pat);
    auto flags = std::regex::ECMAScript;
    if (!match_case) flags |= std::regex::icase;
    std::vector<int> idx = build_char_index(src);
    std::vector<int> out;
    try {
        std::regex re(final_pat, flags);
        for (auto it = std::sregex_iterator(src.begin(), src.end(), re);
             it != std::sregex_iterator(); ++it) {
            if (it->length() == 0) continue;
            size_t s = (size_t)it->position();
            size_t e = s + it->length();
            out.push_back(idx[s]);
            out.push_back(idx[e]);
        }
    } catch (...) { return nullptr; }
    if (out.empty()) {
        *out_count = 0;
        int* r = (int*)malloc(sizeof(int));
        if (!r) return nullptr;
        return r;
    }
    *out_count = (int)out.size();
    int* r = (int*)malloc(out.size() * sizeof(int));
    if (!r) { *out_count = 0; return nullptr; }
    memcpy(r, out.data(), out.size() * sizeof(int));
    return r;
}
EXPORT void np_count_stats(const char* text, int64_t* out_chars, int64_t* out_lines, int64_t* out_words) {
    *out_chars = *out_lines = *out_words = 0;
    if (!text) return;
    const char* p = text;
    int64_t chars = 0, lines = 1, words = 0;
    bool in_word = false;
    for (; *p; ) {
        size_t n = utf8_len((unsigned char)*p);
        chars++;
        if (*p == '\n') { lines++; in_word = false; }
        else {
            unsigned char c = (unsigned char)*p;
            bool w = (n == 1) && (std::isalnum(c) || c == '_');
            if (w && !in_word) words++;
            in_word = w;
        }
        p += n;
    }
    *out_chars = chars; *out_lines = lines; *out_words = words;
}
EXPORT char* np_sort_lines(const char* text, int ascending, int ignore_case, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::string src(text);
    std::vector<std::string> lines;
    size_t pos = 0;
    while (true) {
        size_t nl = src.find('\n', pos);
        if (nl == std::string::npos) { lines.push_back(src.substr(pos)); break; }
        lines.push_back(src.substr(pos, nl - pos));
        pos = nl + 1;
    }
    auto lower = [](std::string s){ for (auto& c : s) c = (char)::tolower((unsigned char)c); return s; };
    std::stable_sort(lines.begin(), lines.end(),
        [&](const std::string& a, const std::string& b) {
            std::string ka = ignore_case ? lower(a) : a;
            std::string kb = ignore_case ? lower(b) : b;
            return ascending ? (ka < kb) : (ka > kb);
        });
    std::string res;
    for (size_t i = 0; i < lines.size(); i++) { if (i) res += '\n'; res += lines[i]; }
    *out_len = (int)res.size();
    char* r = (char*)malloc(res.size() + 1);
    if (!r) { *out_len = 0; return nullptr; }
    memcpy(r, res.data(), res.size()); r[res.size()] = '\0';
    return r;
}
EXPORT char* np_remove_duplicate_lines(const char* text, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::string src(text);
    std::vector<std::string> lines, uniq;
    size_t pos = 0;
    while (true) {
        size_t nl = src.find('\n', pos);
        if (nl == std::string::npos) { lines.push_back(src.substr(pos)); break; }
        lines.push_back(src.substr(pos, nl - pos));
        pos = nl + 1;
    }
    std::unordered_set<std::string> seen;
    seen.reserve(lines.size());
    for (auto& l : lines) {
        if (seen.insert(l).second) uniq.push_back(l);
    }
    std::string res;
    for (size_t i = 0; i < uniq.size(); i++) { if (i) res += '\n'; res += uniq[i]; }
    *out_len = (int)res.size();
    char* r = (char*)malloc(res.size() + 1);
    if (!r) { *out_len = 0; return nullptr; }
    memcpy(r, res.data(), res.size()); r[res.size()] = '\0';
    return r;
}
EXPORT char* np_toggle_comment(const char* text, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::string src(text);
    std::vector<std::string> lines;
    size_t pos = 0;
    bool all_commented = true;
    bool has_non_empty = false;
    while (true) {
        size_t nl = src.find('\n', pos);
        std::string line = (nl == std::string::npos) ? src.substr(pos) : src.substr(pos, nl - pos);
        lines.push_back(line);
        size_t first = line.find_first_not_of(" \t");
        if (first != std::string::npos) {
            has_non_empty = true;
            if (line.compare(first, 2, "//") != 0) all_commented = false;
        }
        if (nl == std::string::npos) break;
        pos = nl + 1;
    }
    std::string res;
    for (size_t i = 0; i < lines.size(); i++) {
        std::string l = lines[i];
        if (has_non_empty) {
            if (all_commented) {
                size_t first = l.find("//");
                if (first != std::string::npos) {
                    l.erase(first, 2);
                    if (first < l.size() && l[first] == ' ') l.erase(first, 1);
                }
            } else {
                size_t first = l.find_first_not_of(" \t");
                if (first != std::string::npos) l.insert(first, "// ");
            }
        }
        res += l;
        if (i < lines.size() - 1) res += '\n';
    }
    *out_len = (int)res.size();
    char* r = (char*)malloc(res.size() + 1);
    if (!r) { *out_len = 0; return nullptr; }
    memcpy(r, res.data(), res.size()); r[res.size()] = '\0';
    return r;
}
EXPORT int* np_find_word(const char* text, const char* word, int* out_count) {
    *out_count = 0;
    if (!text || !word || !*word) return nullptr;
    std::string src(text);
    std::string escaped = regex_escape(word);
    std::string pattern = "\\b" + escaped + "\\b";
    std::vector<int> idx = build_char_index(src);
    std::vector<int> out;
    try {
        std::regex re(pattern);
        for (auto it = std::sregex_iterator(src.begin(), src.end(), re); it != std::sregex_iterator(); ++it) {
            if (it->length() == 0) continue;
            size_t s = (size_t)it->position();
            size_t e = s + it->length();
            out.push_back(idx[s]);
            out.push_back(idx[e]);
        }
    } catch (...) { return nullptr; }
    if (out.empty()) {
        *out_count = 0;
        int* r = (int*)malloc(sizeof(int));
        if (!r) return nullptr;
        return r;
    }
    *out_count = (int)out.size();
    int* r = (int*)malloc(out.size() * sizeof(int));
    if (!r) { *out_count = 0; return nullptr; }
    memcpy(r, out.data(), out.size() * sizeof(int));
    return r;
}
EXPORT char* np_convert_case(const char* text, int mode, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::string s(text);
    if (mode == 0) {
        for (auto& c : s) c = std::toupper((unsigned char)c);
    } else if (mode == 1) {
        for (auto& c : s) c = std::tolower((unsigned char)c);
    } else if (mode == 2) {
        bool start = true;
        for (auto& c : s) {
            if (start && std::isalpha((unsigned char)c)) {
                c = std::toupper((unsigned char)c);
                start = false;
            } else if (c == '\n') {
                start = true;
            } else if (!std::isspace((unsigned char)c)) {
                start = false;
            }
        }
    } else if (mode == 3) {
        bool new_word = true;
        for (auto& c : s) {
            if (std::isalnum((unsigned char)c)) {
                c = new_word ? std::toupper((unsigned char)c) : std::tolower((unsigned char)c);
                new_word = false;
            } else {
                new_word = true;
            }
        }
    }
    *out_len = (int)s.size();
    char* r = (char*)malloc(s.size() + 1);
    if (!r) return nullptr;
    memcpy(r, s.data(), s.size());
    r[s.size()] = '\0';
    return r;
}

EXPORT char* np_add_line_numbers(const char* text, int start_num, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::string res;
    std::string s(text);
    size_t pos = 0;
    while (pos <= s.size()) {
        size_t e = s.find('\n', pos);
        if (e == std::string::npos) e = s.size();
        res += std::to_string(start_num++) + ". ";
        res += s.substr(pos, e - pos);
        if (e < s.size()) res += '\n';
        if (e >= s.size()) break;
        pos = e + 1;
    }
    *out_len = (int)res.size();
    char* r = (char*)malloc(res.size() + 1);
    if (!r) return nullptr;
    memcpy(r, res.data(), res.size());
    r[res.size()] = '\0';
    return r;
}

EXPORT char* np_remove_line_numbers(const char* text, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::string res;
    std::string s(text);
    size_t pos = 0;
    while (pos <= s.size()) {
        size_t e = s.find('\n', pos);
        if (e == std::string::npos) e = s.size();
        std::string line = s.substr(pos, e - pos);
        size_t first = line.find_first_not_of(" \t");
        if (first != std::string::npos) {
            size_t i = first;
            while (i < line.size() && std::isdigit((unsigned char)line[i])) i++;
            if (i < line.size() && line[i] == '.') {
                i++;
                if (i < line.size() && line[i] == ' ') i++;
                line.erase(first, i - first);
            }
        }
        res += line;
        if (e < s.size()) res += '\n';
        if (e >= s.size()) break;
        pos = e + 1;
    }
    *out_len = (int)res.size();
    char* r = (char*)malloc(res.size() + 1);
    if (!r) return nullptr;
    memcpy(r, res.data(), res.size());
    r[res.size()] = '\0';
    return r;
}

EXPORT char* np_get_indent(const char* line_text, int indent_size, int* out_len) {
    *out_len = 0;
    if (!line_text) return nullptr;
    std::string line(line_text);
    std::string indent = "";
    size_t i = 0;
    while (i < line.size() && (line[i] == ' ' || line[i] == '\t')) {
        indent += line[i];
        i++;
    }
    std::string stripped = line.substr(i);
    if (!stripped.empty() && stripped[0] == '}') {
        if (indent.length() >= (size_t)indent_size) {
            indent = indent.substr(0, indent.length() - indent_size);
        }
    }
    size_t end = line.find_last_not_of(" \t\r\n");
    if (end != std::string::npos && line[end] == '{') {
        indent += std::string(indent_size, ' ');
    }
    *out_len = (int)indent.size();
    char* r = (char*)malloc(indent.size() + 1);
    if (!r) return nullptr;
    memcpy(r, indent.data(), indent.size());
    r[indent.size()] = '\0';
    return r;
}
EXPORT void np_free(void* p) { free(p); }
static std::vector<std::string> split_string_lines(const std::string& s) {
    std::vector<std::string> lines;
    size_t pos = 0;
    while (pos < s.size()) {
        size_t nl = s.find('\n', pos);
        if (nl == std::string::npos) {
            size_t len = s.size() - pos;
            if (len > 0 && s[pos + len - 1] == '\r') len--;
            lines.push_back(s.substr(pos, len));
            break;
        }
        size_t len = nl - pos;
        if (len > 0 && s[pos + len - 1] == '\r') len--;
        lines.push_back(s.substr(pos, len));
        pos = nl + 1;
    }
    return lines;
}

EXPORT char* np_diff_text(const char* text1, const char* text2, int* out_len) {
    *out_len = 0;
    if (!text1 || !text2) return nullptr;
    
    std::vector<std::string> A = split_string_lines(text1);
    std::vector<std::string> B = split_string_lines(text2);
    
    int N = A.size();
    int M = B.size();
    if ((int64_t)N * M > 20000000) return nullptr;
    
    if (N == 0 && M == 0) {
        char* r = (char*)malloc(1);
        if (!r) return nullptr;
        r[0] = '\0';
        return r;
    }
    std::vector<size_t> hashA(N), hashB(M);
    std::hash<std::string> hasher;
    for(int i = 0; i < N; ++i) hashA[i] = hasher(A[i]);
    for(int j = 0; j < M; ++j) hashB[j] = hasher(B[j]);
    std::vector<std::vector<short>> dp(N + 1, std::vector<short>(M + 1, 0));
    for (int i = 1; i <= N; ++i) {
        for (int j = 1; j <= M; ++j) {
            if (hashA[i - 1] == hashB[j - 1]) {
                dp[i][j] = dp[i - 1][j - 1] + 1;
            } else {
                int val1 = dp[i - 1][j];
                int val2 = dp[i][j - 1];
                dp[i][j] = (val1 > val2) ? val1 : val2;
            }
        }
    }
    
    std::string out;
    out.reserve(strlen(text1) + strlen(text2) + 1024);
    
    int i = N, j = M;
    std::vector<std::pair<char, std::string>> result;
    while (i > 0 && j > 0) {
        if (hashA[i - 1] == hashB[j - 1]) {
            result.push_back({' ', A[i - 1]});
            i--; j--;
        } else if (dp[i - 1][j] >= dp[i][j - 1]) {
            result.push_back({'-', A[i - 1]});
            i--;
        } else {
            result.push_back({'+', B[j - 1]});
            j--;
        }
    }
    while (i > 0) {
        result.push_back({'-', A[i - 1]});
        i--;
    }
    while (j > 0) {
        result.push_back({'+', B[j - 1]});
        j--;
    }
    for (auto it = result.rbegin(); it != result.rend(); ++it) {
        out += it->first;
        out += ' ';
        out += it->second;
        out += '\n';
    }
    
    *out_len = (int)out.size();
    char* r = (char*)malloc(out.size() + 1);
    if (!r) { *out_len = 0; return nullptr; }
    memcpy(r, out.data(), out.size()); 
    r[out.size()] = '\0';
    return r;
}