#define NOMINMAX
#include <string>
#include <vector>
#include <regex>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <filesystem>
#include <unordered_set>
#include <unordered_map>
#include <map>
#include <mutex>
#include <string_view>
#include <memory>

namespace fs = std::filesystem;

#ifndef _WIN32_WINNT
#  define _WIN32_WINNT 0x0602
#endif
#define EXPORT extern "C" __declspec(dllexport)
#include <windows.h>
#include <shellapi.h>
#include <objbase.h>

static size_t utf8_len(unsigned char c) {
    if (c < 0x80) return 1;
    if ((c & 0xE0) == 0xC0) return 2;
    if ((c & 0xF0) == 0xE0) return 3;
    if ((c & 0xF8) == 0xF0) return 4;
    return 1;
}

static bool is_valid_utf8(const std::string& str) {
    int i = 0, ix = (int)str.length();
    while (i < ix) {
        unsigned char c = (unsigned char)str[i];
        int n = 0;
        if (c <= 0x7f) n = 0;
        else if ((c & 0xE0) == 0xC0) { n = 1; c &= 0x1F; }
        else if ((c & 0xF0) == 0xE0) { n = 2; c &= 0x0F; }
        else if ((c & 0xF8) == 0xF0) { n = 3; c &= 0x07; }
        else return false;
        if (i + n >= ix) return false;
        for (int j = 0; j < n; j++) {
            i++;
            if (((unsigned char)str[i] & 0xC0) != 0x80) return false;
            c = (c << 6) | ((unsigned char)str[i] & 0x3F);
        }
        if (c > 0x10FFFF || (c >= 0xD800 && c <= 0xDFFF)) return false;
        i++;
    }
    return true;
}

static std::vector<int> build_char_index(const std::string& s) {
    std::vector<int> idx(s.size() + 1);
    int cc = 0;
    size_t k = 0;
    while (k < s.size()) {
        idx[k] = cc;
        unsigned char c = (unsigned char)s[k];
        size_t n = 1;
        if ((c & 0x80) == 0) n = 1;
        else if ((c & 0xE0) == 0xC0) n = 2;
        else if ((c & 0xF0) == 0xE0) n = 3;
        else if ((c & 0xF8) == 0xF0) n = 4;
        else n = 1;
        bool ok = (k + n <= s.size());
        if (ok && n > 1) {
            for (size_t j = 1; j < n; j++) {
                if (((unsigned char)s[k + j] & 0xC0) != 0x80) { ok = false; break; }
            }
        }
        if (!ok) n = 1;
        for (size_t j = 1; j < n; j++) idx[k + j] = cc;
        k += n;
        cc++;
    }
    idx[s.size()] = cc;
    return idx;
}

static void map_char_pos(int cs, int char_total, const std::vector<int>& line_starts, int& li, int& col) {
    if (cs < 0) cs = 0;
    if (cs > char_total) cs = char_total;
    std::vector<int>::const_iterator it = std::upper_bound(line_starts.begin(), line_starts.end(), cs);
    li = (int)(it - line_starts.begin()) - 1;
    if (li < 0) li = 0;
    col = cs - line_starts[li];
}

template <typename T>
static void sort_ac_candidates(std::vector<T>& cands) {
    std::sort(cands.begin(), cands.end(), [](const T& a, const T& b) {
        if (a.exact != b.exact) return a.exact > b.exact;
        if (a.kw != b.kw) return a.kw > b.kw;
        if (a.freq != b.freq) return a.freq > b.freq;
        if (a.w.size() != b.w.size()) return a.w.size() < b.w.size();
        return a.w < b.w;
    });
}

static std::string utf16_to_utf8(const std::string& utf16, bool is_le) {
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
}

static std::string ansi_to_utf8(const std::string& ansi) {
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
}

static char* dup_string(const std::string& s, int* out_len) {
    char* r = (char*)malloc(s.size() + 1);
    if (!r) { if (out_len) *out_len = 0; return nullptr; }
    memcpy(r, s.data(), s.size());
    r[s.size()] = '\0';
    if (out_len) *out_len = (int)s.size();
    return r;
}

EXPORT char* np_read_file(const char* path, int* out_enc_id, int* out_line_ending, int* out_len) {
    *out_enc_id = 0; *out_line_ending = 0; *out_len = 0;
    if (!path) return nullptr;
    std::ifstream file;
    try {
        file.open(std::filesystem::u8path(path), std::ios::binary | std::ios::ate);
    } catch (...) { return nullptr; }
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
    if (raw.empty()) return dup_string("", out_len);
    if (raw.find("\r\n") != std::string::npos) *out_line_ending = 1;
    int enc_id = 0;
    std::string content = raw;
    if (raw.size() >= 3 && (unsigned char)raw[0] == 0xEF &&
        (unsigned char)raw[1] == 0xBB && (unsigned char)raw[2] == 0xBF) {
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
    return dup_string(content, out_len);
}
enum NpTagId {
    TAG_CPP_KEYWORD = 0,
    TAG_CPP_TYPE    = 1,
    TAG_CPP_NUMBER  = 2,
    TAG_CPP_PREPROC = 3,
    TAG_CPP_COMMENT = 4,
    TAG_CPP_STRING  = 5,
    TAG_LANG_KEYWORD   = 6,
    TAG_LANG_CLASS     = 7,
    TAG_LANG_FUNC      = 8,
    TAG_LANG_BUILTIN   = 9,
    TAG_LANG_STRING    = 10,
    TAG_LANG_COMMENT   = 11,
    TAG_LANG_NUMBER    = 12,
    TAG_LANG_OP        = 13,
    TAG_LANG_PUNC      = 14,
    TAG_LANG_VARIABLE  = 15,
    TAG_LANG_TAG       = 16,
    TAG_LANG_ATTRIBUTE = 17,
    TAG_LANG_REGEX     = 18,
    TAG_LANG_ESCAPE    = 19,
    TAG_LANG_DECORATOR = 20,
    TAG_LANG_HEADING   = 21,
    TAG_LANG_BOLD      = 22,
    TAG_LANG_ITALIC    = 23,
    TAG_CPP_DISABLED   = 24,
    TAG_LANG_SECTION   = 25,
    TAG_LANG_TYPE      = 26
};

enum NpLangId {
    NP_LANG_TEXT = 0,
    NP_LANG_CPP,
    NP_LANG_PYTHON,
    NP_LANG_JS,
    NP_LANG_JAVA,
    NP_LANG_GO,
    NP_LANG_RUST,
    NP_LANG_PHP,
    NP_LANG_RUBY,
    NP_LANG_LUA,
    NP_LANG_R,
    NP_LANG_SQL,
    NP_LANG_SHELL,
    NP_LANG_BATCH,
    NP_LANG_HTML,
    NP_LANG_CSS,
    NP_LANG_JSON,
    NP_LANG_YAML,
    NP_LANG_MARKDOWN,
    NP_LANG_DIFF,
    NP_LANG_DOCKER,
    NP_LANG_MAKE,
    NP_LANG_CMAKE,
    NP_LANG_PERL,
    NP_LANG_VERILOG,
    NP_LANG_VHDL,
    NP_LANG_SWIFT,
    NP_LANG_TOML,
    NP_LANG_INI,
    NP_LANG_TERRAFORM
};

struct NpUdlDef {
    int id = 0;
    std::string name;
    std::string display;
    std::vector<std::string> extensions;
    bool case_sensitive = false;
    std::unordered_set<std::string> keywords_lookup;
    std::unordered_set<std::string> types_lookup;
    std::unordered_set<std::string> builtins_lookup;
    std::vector<std::string> keyword_words;
    std::vector<std::string> type_words;
    std::vector<std::string> builtin_words;
    std::vector<std::string> line_comments;
    std::string block_start;
    std::string block_end;
    std::vector<std::string> string_delimiters;
    std::string escape_char;
    bool highlight_numbers = true;
    bool multiline_strings = false;
    bool fold_brackets = true;
};
static std::vector<NpUdlDef> g_udl_defs;
static std::unordered_map<std::string, int> g_udl_by_name;
static const NpUdlDef* np_udl_by_id(int id) {
    if (id <= 0 || id > (int)g_udl_defs.size()) return nullptr;
    return &g_udl_defs[(size_t)id - 1];
}

struct NpLexerState {
    int in_block_comment;
    int in_raw_string;
    char raw_delim[16];
    int raw_delim_len;
    int string_quote;
    int in_multi_string;
    int preproc_depth;
    int preproc_disabled;
    int sub_lang;
    int at_line_start;
    int fold_depth;
    int lang_id;
};

static NpLexerState np_make_initial_state(int lang_id) {
    NpLexerState st{};
    st.at_line_start = 1;
    st.lang_id = lang_id;
    return st;
}

struct NpRangeEx {
    size_t start;
    size_t end;
    int tag;
    int fold;
};

static inline bool np_is_ident_start(unsigned char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' || c >= 0x80;
}
static inline bool np_is_ident_char(unsigned char c) {
    return np_is_ident_start(c) || (c >= '0' && c <= '9');
}
static inline bool np_is_digit(unsigned char c) { return c >= '0' && c <= '9'; }
static inline bool np_is_hex(unsigned char c) {
    return np_is_digit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}
static inline char np_lower(char c) {
    return (c >= 'A' && c <= 'Z') ? (char)(c - 'A' + 'a') : c;
}
static std::string np_to_lower(const std::string& s) {
    std::string out; out.reserve(s.size());
    for (char c : s) out.push_back(np_lower(c));
    return out;
}
static std::string np_udl_trim(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && (unsigned char)s[a] <= ' ') a++;
    while (b > a && (unsigned char)s[b - 1] <= ' ') b--;
    return s.substr(a, b - a);
}
static bool np_udl_ext_matches(const std::string& filename, const NpUdlDef& def) {
    if (filename.empty() || def.extensions.empty()) return false;
    size_t slash = filename.find_last_of("/\\");
    std::string base = np_to_lower(slash == std::string::npos ? filename : filename.substr(slash + 1));
    if (base.empty()) return false;
    for (const auto& raw_ext : def.extensions) {
        std::string ext = np_to_lower(np_udl_trim(raw_ext));
        while (!ext.empty() && (ext[0] == '.' || ext[0] == '*')) ext.erase(0, 1);
        if (ext.empty()) continue;
        if (base == ext) return true;
        std::string suffix = "." + ext;
        if (base.size() > suffix.size() &&
            base.compare(base.size() - suffix.size(), suffix.size(), suffix) == 0) return true;
    }
    return false;
}
static const NpUdlDef* np_udl_resolve(const std::string& filename, const std::string& forced) {
    if (g_udl_defs.empty()) return nullptr;
    std::string low = np_to_lower(np_udl_trim(forced));
    if (!low.empty()) {
        if (low == "auto" || low == "auto (by file extension)" || low == "text_only") {
            low.clear();
        } else if (low.compare(0, 4, "udl:") == 0) {
            std::string target = np_udl_trim(low.substr(4));
            if (target.empty()) return nullptr;
            auto it = g_udl_by_name.find(target);
            return it == g_udl_by_name.end() ? nullptr : &g_udl_defs[(size_t)it->second];
        } else {
            auto it = g_udl_by_name.find(low);
            return it == g_udl_by_name.end() ? nullptr : &g_udl_defs[(size_t)it->second];
        }
    }
    for (const auto& def : g_udl_defs) {
        if (np_udl_ext_matches(filename, def)) return &def;
    }
    return nullptr;
}

static const std::unordered_set<std::string_view>& np_kw_php();
static const std::unordered_set<std::string_view>& np_kw_ruby();
static const std::unordered_set<std::string_view>& np_kw_lua();
static const std::unordered_set<std::string_view>& np_kw_r();
static const std::unordered_set<std::string_view>& np_kw_css();
static const std::unordered_set<std::string_view>& np_kw_html();
static const std::unordered_set<std::string_view>& np_kw_docker();
static const std::unordered_set<std::string_view>& np_kw_make();
static const std::unordered_set<std::string_view>& np_kw_cmake();
static const std::unordered_set<std::string_view>& np_kw_perl();
static const std::unordered_set<std::string_view>& np_builtin_perl();
static const std::unordered_set<std::string_view>& np_kw_swift();
static const std::unordered_set<std::string_view>& np_type_swift();
static const std::unordered_set<std::string_view>& np_builtin_swift();
static const std::unordered_set<std::string_view>& np_kw_verilog();
static const std::unordered_set<std::string_view>& np_type_verilog();
static const std::unordered_set<std::string_view>& np_kw_vhdl();
static const std::unordered_set<std::string_view>& np_kw_terraform();
static const std::unordered_set<std::string_view>& np_builtin_terraform();
static bool np_istarts_with_ci(const std::string& w, const std::string& low_prefix);

static NpLangId np_detect_lang(const std::string& filename, const std::string& forced) {
    std::string lang = forced;
    if (lang.empty() && !filename.empty()) {
        size_t slash = filename.find_last_of("/\\");
        std::string base = (slash == std::string::npos) ? filename : filename.substr(slash + 1);
        std::string lower_base = np_to_lower(base);
        if (lower_base == "dockerfile" || np_istarts_with_ci(lower_base, "dockerfile.")) return NP_LANG_DOCKER;
        if (lower_base == "makefile" || lower_base == "gnumakefile" || np_istarts_with_ci(lower_base, "makefile.")) return NP_LANG_MAKE;
        if (lower_base == "cmakelists.txt") return NP_LANG_CMAKE;
        if (lower_base == ".editorconfig" || lower_base == ".gitconfig" || lower_base == ".npmrc" ||
            lower_base == "pip.ini" || lower_base == "setup.cfg" || lower_base == "tox.ini") return NP_LANG_INI;
        if (lower_base == "jenkinsfile" || lower_base == "gemfile" || lower_base == "rakefile" ||
            lower_base == "vagrantfile" || lower_base == "podfile" || lower_base == "fastfile") return NP_LANG_RUBY;
        if (lower_base == "justfile" || lower_base == "justfile.") return NP_LANG_MAKE;
        if (lower_base == ".bashrc" || lower_base == ".zshrc" || lower_base == ".profile" ||
            lower_base == ".bash_profile") return NP_LANG_SHELL;
        if (lower_base == "go.mod" || lower_base == "go.sum") return NP_LANG_GO;
        size_t dot = lower_base.find_last_of('.');
        if (dot != std::string::npos) lang = lower_base.substr(dot + 1);
    }
    lang = np_to_lower(lang);
    if (lang == "cpp" || lang == "c++" || lang == "c" || lang == "h" || lang == "hpp" ||
        lang == "cc" || lang == "cxx" || lang == "hxx" || lang == "hh" || lang == "ino")
        return NP_LANG_CPP;
    if (lang == "py" || lang == "pyw" || lang == "python") return NP_LANG_PYTHON;
    if (lang == "js" || lang == "jsx" || lang == "ts" || lang == "tsx" ||
        lang == "javascript" || lang == "typescript" || lang == "mjs" || lang == "cjs")
        return NP_LANG_JS;
    if (lang == "java" || lang == "kt" || lang == "kts" || lang == "kotlin" ||
        lang == "cs" || lang == "csharp" || lang == "scala" || lang == "groovy")
        return NP_LANG_JAVA;
    if (lang == "swift") return NP_LANG_SWIFT;
    if (lang == "go" || lang == "golang") return NP_LANG_GO;
    if (lang == "rs" || lang == "rust") return NP_LANG_RUST;
    if (lang == "php") return NP_LANG_PHP;
    if (lang == "rb" || lang == "rbw" || lang == "ruby" || lang == "gemspec") return NP_LANG_RUBY;
    if (lang == "lua") return NP_LANG_LUA;
    if (lang == "r") return NP_LANG_R;
    if (lang == "sql") return NP_LANG_SQL;
    if (lang == "sh" || lang == "bash" || lang == "zsh" || lang == "shell" || lang == "ksh") return NP_LANG_SHELL;
    if (lang == "bat" || lang == "cmd" || lang == "batch" || lang == "ps1" ||
        lang == "powershell") return NP_LANG_BATCH;
    if (lang == "html" || lang == "htm" || lang == "xml" || lang == "svg" ||
        lang == "xhtml" || lang == "vue") return NP_LANG_HTML;
    if (lang == "css" || lang == "scss" || lang == "less") return NP_LANG_CSS;
    if (lang == "json" || lang == "jsonc" || lang == "json5") return NP_LANG_JSON;
    if (lang == "yaml" || lang == "yml") return NP_LANG_YAML;
    if (lang == "toml") return NP_LANG_TOML;
    if (lang == "ini" || lang == "cfg" || lang == "conf" || lang == "properties" ||
        lang == "editorconfig" || lang == "gitconfig" || lang == "npmrc") return NP_LANG_INI;
    if (lang == "md" || lang == "markdown" || lang == "mdown" || lang == "mkd") return NP_LANG_MARKDOWN;
    if (lang == "diff" || lang == "patch") return NP_LANG_DIFF;
    if (lang == "docker" || lang == "dockerfile") return NP_LANG_DOCKER;
    if (lang == "make" || lang == "mk" || lang == "makefile" || lang == "just") return NP_LANG_MAKE;
    if (lang == "cmake") return NP_LANG_CMAKE;
    if (lang == "pl" || lang == "pm" || lang == "t" || lang == "pod" || lang == "perl") return NP_LANG_PERL;
    if (lang == "v" || lang == "sv" || lang == "svh" || lang == "vh" ||
        lang == "verilog" || lang == "systemverilog") return NP_LANG_VERILOG;
    if (lang == "vhd" || lang == "vhdl") return NP_LANG_VHDL;
    if (lang == "tf" || lang == "tfvars" || lang == "hcl" || lang == "terraform") return NP_LANG_TERRAFORM;
    return NP_LANG_TEXT;
}

static const std::unordered_set<std::string_view>& np_kw_cpp() {
    static const std::unordered_set<std::string_view> s = {
        "alignas","alignof","and","and_eq","asm","auto","bitand","bitor","bool","break",
        "case","catch","char","char8_t","char16_t","char32_t","class","compl","concept",
        "const","consteval","constexpr","constinit","const_cast","continue","co_await",
        "co_return","co_yield","decltype","default","delete","do","double","dynamic_cast",
        "else","enum","explicit","export","extern","false","float","for","friend","goto",
        "if","inline","int","long","mutable","namespace","new","noexcept","not","not_eq",
        "nullptr","operator","or","or_eq","private","protected","public","register",
        "reinterpret_cast","requires","return","short","signed","sizeof","static",
        "static_assert","static_cast","struct","switch","template","this","thread_local",
        "throw","true","try","typedef","typeid","typename","union","unsigned","using",
        "virtual","void","volatile","wchar_t","while","xor","xor_eq"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_type_cpp() {
    static const std::unordered_set<std::string_view> s = {
        "size_t","ssize_t","ptrdiff_t","int8_t","int16_t","int32_t","int64_t",
        "uint8_t","uint16_t","uint32_t","uint64_t","intptr_t","uintptr_t",
        "std","string","wstring","vector","map","unordered_map","set","unordered_set",
        "pair","tuple","shared_ptr","unique_ptr","weak_ptr","optional","variant","any",
        "string_view","array","deque","list","queue","stack","function"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_python() {
    static const std::unordered_set<std::string_view> s = {
        "False","None","True","and","as","assert","async","await","break","class",
        "continue","def","del","elif","else","except","finally","for","from","global",
        "if","import","in","is","lambda","nonlocal","not","or","pass","raise","return",
        "try","while","with","yield","match","case"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_builtin_python() {
    static const std::unordered_set<std::string_view> s = {
        "int","float","str","bool","list","dict","set","tuple","bytes","bytearray",
        "object","type","print","len","range","enumerate","zip","map","filter","sum",
        "min","max","abs","all","any","open","isinstance","issubclass","super","self",
        "Exception","ValueError","TypeError","KeyError","IndexError","RuntimeError"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_js() {
    static const std::unordered_set<std::string_view> s = {
        "var","let","const","function","return","if","else","for","while","do",
        "switch","case","default","break","continue","try","catch","finally","throw",
        "new","delete","typeof","instanceof","in","of","class","extends","super","this",
        "import","export","from","as","async","await","yield","true","false","null",
        "undefined","interface","type","enum","public","private","protected","readonly",
        "static","void","any","unknown","never","number","string","boolean"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_java() {
    static const std::unordered_set<std::string_view> s = {
        "public","private","protected","class","interface","enum","extends","implements",
        "static","final","abstract","synchronized","volatile","transient","native",
        "void","int","long","double","float","boolean","char","byte","short","var",
        "if","else","for","while","do","switch","case","default","break","continue",
        "return","try","catch","finally","throw","throws","new","this","super",
        "import","package","true","false","null","namespace","using","struct","string",
        "bool","async","await","readonly","override","virtual","sealed","record"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_go() {
    static const std::unordered_set<std::string_view> s = {
        "break","case","chan","const","continue","default","defer","else","fallthrough",
        "for","func","go","goto","if","import","interface","map","package","range",
        "return","select","struct","switch","type","var","true","false","nil","iota",
        "any","comparable"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_type_go() {
    static const std::unordered_set<std::string_view> s = {
        "bool","byte","rune","string","error","int","int8","int16","int32","int64",
        "uint","uint8","uint16","uint32","uint64","uintptr","float32","float64",
        "complex64","complex128"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_builtin_go() {
    static const std::unordered_set<std::string_view> s = {
        "append","cap","clear","close","complex","copy","delete","imag","len","make",
        "max","min","new","panic","print","println","real","recover"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_rust() {
    static const std::unordered_set<std::string_view> s = {
        "fn","let","mut","const","static","struct","enum","trait","impl","type","pub",
        "mod","use","crate","super","self","Self","if","else","match","for","while",
        "loop","in","return","break","continue","where","as","ref","move","async",
        "await","unsafe","extern","true","false","dyn","box"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_sql() {
    static const std::unordered_set<std::string_view> s = {
        "SELECT","FROM","WHERE","INSERT","INTO","VALUES","UPDATE","SET","DELETE",
        "CREATE","TABLE","DROP","ALTER","INDEX","VIEW","JOIN","INNER","LEFT","RIGHT",
        "OUTER","ON","AS","AND","OR","NOT","NULL","IS","IN","LIKE","BETWEEN","ORDER",
        "BY","GROUP","HAVING","LIMIT","OFFSET","UNION","ALL","DISTINCT","CASE","WHEN",
        "THEN","ELSE","END","PRIMARY","KEY","FOREIGN","REFERENCES","DEFAULT","TRUE","FALSE"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_shell() {
    static const std::unordered_set<std::string_view> s = {
        "if","then","else","elif","fi","for","in","do","done","while","until","case",
        "esac","function","return","exit","local","export","readonly","unset","shift",
        "break","continue","source","alias"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_batch() {
    static const std::unordered_set<std::string_view> s = {
        "echo","set","if","else","for","in","do","goto","call","exit","pause","cd",
        "dir","copy","move","del","ren","start","title","color","cls","setlocal","endlocal",
        "function","param","begin","process","end","foreach","while","switch","return",
        "true","false","null","class","using","namespace","public","private","static"
    };
    return s;
}

static void np_emit_range(std::vector<NpRangeEx>& out, size_t s, size_t e, int tag, int fold = 0) {
    if (e <= s) return;
    if (!out.empty() && out.back().end == s && out.back().tag == tag && out.back().fold == fold) {
        out.back().end = e;
    } else {
        out.push_back({s, e, tag, fold});
    }
}

static size_t np_find_line_end(const std::string& src, size_t i, size_t end) {
    size_t e = src.find('\n', i);
    if (e == std::string::npos || e > end) return end;
    return e;
}

static size_t np_scan_number(const std::string& src, size_t i, size_t end) {
    size_t n = end;
    if (i + 1 < n && src[i] == '0' && (src[i+1] == 'x' || src[i+1] == 'X')) {
        i += 2;
        while (i < n && (np_is_hex((unsigned char)src[i]) || src[i] == '_' || src[i] == '\'')) i++;
    } else if (i + 1 < n && src[i] == '0' && (src[i+1] == 'b' || src[i+1] == 'B')) {
        i += 2;
        while (i < n && (src[i] == '0' || src[i] == '1' || src[i] == '_' || src[i] == '\'')) i++;
    } else {
        while (i < n && (np_is_digit((unsigned char)src[i]) || src[i] == '_' || src[i] == '\'')) i++;
        if (i < n && src[i] == '.' && i + 1 < n && np_is_digit((unsigned char)src[i+1])) {
            i++;
            while (i < n && (np_is_digit((unsigned char)src[i]) || src[i] == '_' || src[i] == '\'')) i++;
        } else if (i < n && src[i] == '.') {
            i++;
        }
        if (i < n && (src[i] == 'e' || src[i] == 'E')) {
            size_t save = i++;
            if (i < n && (src[i] == '+' || src[i] == '-')) i++;
            if (i < n && np_is_digit((unsigned char)src[i])) {
                while (i < n && np_is_digit((unsigned char)src[i])) i++;
            } else i = save;
        }
    }
    while (i < n && (src[i]=='u'||src[i]=='U'||src[i]=='l'||src[i]=='L'||
                     src[i]=='f'||src[i]=='F'||src[i]=='d'||src[i]=='D'||
                     src[i]=='i'||src[i]=='I')) i++;
    return i;
}

static void np_emit_block_with_lines(const std::string& src, size_t s, size_t e,
                                     int tag, const NpLexerState& block_st, int fold,
                                     std::vector<NpRangeEx>& out,
                                     std::vector<NpLexerState>& line_states) {
    np_emit_range(out, s, e, tag, fold);
    for (size_t k = s; k < e; k++) {
        if (src[k] == '\n') line_states.push_back(block_st);
    }
}

static size_t np_scan_string_inline(const std::string& src, size_t i, size_t end,
                                    char quote, int str_tag, int esc_tag,
                                    std::vector<NpRangeEx>& out,
                                    bool sql_double_quote, bool raw_no_escape) {
    size_t start = i++;
    while (i < end) {
        char c = src[i];
        if (!raw_no_escape && c == '\\' && !sql_double_quote) {
            size_t esc_s = i++;
            if (i < end) {
                if (src[i] == 'x' && i + 2 < end &&
                    np_is_hex((unsigned char)src[i+1]) && np_is_hex((unsigned char)src[i+2])) {
                    i += 3;
                } else if ((src[i] == 'u' && i + 4 < end) || (src[i] == 'U' && i + 8 < end)) {
                    i += (src[i] == 'u') ? 5 : 9;
                } else {
                    i++;
                }
            }
            if (esc_tag >= 0) np_emit_range(out, esc_s, i, esc_tag);
            continue;
        }
        if (sql_double_quote && c == '"' && i + 1 < end && src[i+1] == '"') {
            i += 2; continue;
        }
        if (c == quote) {
            i++;
            while (i < end && np_is_ident_char((unsigned char)src[i])) i++;
            np_emit_range(out, start, i, str_tag);
            return i;
        }
        if (c == '\n') {
            np_emit_range(out, start, i, str_tag);
            return i;
        }
        i++;
    }
    np_emit_range(out, start, i, str_tag);
    return i;
}
static void np_highlight_code_generic(const std::string& src, size_t scan_start, size_t scan_end,
                                      NpLangId lang, NpLexerState& st,
                                      std::vector<NpRangeEx>& out,
                                      std::vector<NpLexerState>& line_states) {
    size_t i = scan_start;
    size_t n = scan_end;
    bool cpp = (lang == NP_LANG_CPP);
    int kw_tag = cpp ? TAG_CPP_KEYWORD : TAG_LANG_KEYWORD;
    int type_tag = cpp ? TAG_CPP_TYPE : TAG_LANG_BUILTIN;
    int num_tag = cpp ? TAG_CPP_NUMBER : TAG_LANG_NUMBER;
    int comment_tag = cpp ? TAG_CPP_COMMENT : TAG_LANG_COMMENT;
    int str_tag = cpp ? TAG_CPP_STRING : TAG_LANG_STRING;

    auto get_kw = [&]() -> const std::unordered_set<std::string_view>& {
        switch (lang) {
            case NP_LANG_CPP: return np_kw_cpp();
            case NP_LANG_PYTHON: return np_kw_python();
            case NP_LANG_JS: return np_kw_js();
            case NP_LANG_JAVA: return np_kw_java();
            case NP_LANG_GO: return np_kw_go();
            case NP_LANG_RUST: return np_kw_rust();
            case NP_LANG_SQL: return np_kw_sql();
            case NP_LANG_SHELL: return np_kw_shell();
            case NP_LANG_BATCH: return np_kw_batch();
            case NP_LANG_PHP: return np_kw_php();
            case NP_LANG_RUBY: return np_kw_ruby();
            case NP_LANG_LUA: return np_kw_lua();
            case NP_LANG_R: return np_kw_r();
            case NP_LANG_CSS: return np_kw_css();
            case NP_LANG_HTML: return np_kw_html();
            case NP_LANG_DOCKER: return np_kw_docker();
            case NP_LANG_MAKE: return np_kw_make();
            case NP_LANG_CMAKE: return np_kw_cmake();
            case NP_LANG_PERL: return np_kw_perl();
            case NP_LANG_SWIFT: return np_kw_swift();
            case NP_LANG_VERILOG: return np_kw_verilog();
            case NP_LANG_VHDL: return np_kw_vhdl();
            case NP_LANG_TERRAFORM: return np_kw_terraform();
            default: return np_kw_js();
        }
    };
    auto get_type_set = [&]() -> const std::unordered_set<std::string_view>* {
        switch (lang) {
            case NP_LANG_GO: return &np_type_go();
            case NP_LANG_SWIFT: return &np_type_swift();
            case NP_LANG_VERILOG: return &np_type_verilog();
            default: return nullptr;
        }
    };
    auto get_builtin_set = [&]() -> const std::unordered_set<std::string_view>* {
        switch (lang) {
            case NP_LANG_PYTHON: return &np_builtin_python();
            case NP_LANG_GO: return &np_builtin_go();
            case NP_LANG_PERL: return &np_builtin_perl();
            case NP_LANG_SWIFT: return &np_builtin_swift();
            case NP_LANG_TERRAFORM: return &np_builtin_terraform();
            default: return nullptr;
        }
    };
    const auto& kw = get_kw();
    const auto* type_set = get_type_set();
    const auto* builtin_set = get_builtin_set();
    bool ci_upper_kw = (lang == NP_LANG_SQL || lang == NP_LANG_VHDL || lang == NP_LANG_DOCKER);
    std::string prev_word;

    while (i < n) {
        unsigned char c = (unsigned char)src[i];
        if (st.in_block_comment) {
            size_t close = src.find("*/", i);
            size_t ce = (close == std::string::npos || close + 2 > n) ? n : close + 2;
            NpLexerState block_st = st;
            block_st.in_block_comment = 1;
            np_emit_block_with_lines(src, i, ce, comment_tag, block_st, 0, out, line_states);
            i = ce;
            if (close != std::string::npos && close + 2 <= n) st.in_block_comment = 0;
            continue;
        }
        if (st.in_raw_string) {
            std::string term = ")";
            term.append(st.raw_delim, st.raw_delim_len);
            term.push_back('"');
            size_t close = src.find(term, i);
            size_t ce = (close == std::string::npos || close + term.size() > n) ? n : close + term.size();
            NpLexerState block_st = st;
            block_st.in_raw_string = 1;
            np_emit_block_with_lines(src, i, ce, str_tag, block_st, 0, out, line_states);
            i = ce;
            if (close != std::string::npos && close + term.size() <= n) {
                st.in_raw_string = 0;
                st.raw_delim_len = 0;
            }
            continue;
        }
        if (st.in_multi_string) {
            char q = (char)st.string_quote;
            size_t cs = i;
            size_t p = i;
            if (lang == NP_LANG_PYTHON) {
                while (p < n) {
                    if (src[p] == '\\') { p += 2; continue; }
                    if (p + 2 < n && src[p] == q && src[p+1] == q && src[p+2] == q) {
                        p += 3;
                        st.in_multi_string = 0;
                        st.string_quote = 0;
                        break;
                    }
                    p++;
                }
            } else {
                while (p < n) {
                    if (src[p] == '\\') { p += 2; continue; }
                    if (src[p] == q) {
                        p++;
                        st.in_multi_string = 0;
                        st.string_quote = 0;
                        break;
                    }
                    p++;
                }
            }
            NpLexerState block_st = st;
            block_st.in_multi_string = 1;
            block_st.string_quote = q;
            np_emit_block_with_lines(src, cs, p, str_tag, block_st, 0, out, line_states);
            i = p;
            continue;
        }
        if (cpp && st.preproc_disabled > 0) {
            if (st.at_line_start && c == '#') {
            } else {
                size_t le = np_find_line_end(src, i, n);
                np_emit_range(out, i, le, TAG_CPP_DISABLED, 0);
                i = le;
                continue;
            }
        }
        if (lang == NP_LANG_GO && c == '`') {
            size_t cs = i++;
            while (i < n && src[i] != '`') i++;
            if (i < n) i++;
            NpLexerState block_st = st;
            block_st.in_raw_string = 1;
            np_emit_block_with_lines(src, cs, i, str_tag, block_st, 0, out, line_states);
            st.at_line_start = 0;
            prev_word.clear();
            continue;
        }
        if (lang == NP_LANG_VERILOG && c == '\'' && i + 1 < n &&
            strchr("sSbBoOdDhH", src[i+1])) {
            size_t ns = i;
            size_t j = i + 1;
            if (j < n && (src[j] == 's' || src[j] == 'S')) j++;
            if (j < n && strchr("bBoOdDhH", src[j])) j++;
            while (j < n && (np_is_hex((unsigned char)src[j]) || src[j] == '_' ||
                             src[j] == 'x' || src[j] == 'X' || src[j] == 'z' ||
                             src[j] == 'Z' || src[j] == '?') ) j++;
            np_emit_range(out, ns, j, num_tag);
            i = j;
            st.at_line_start = 0;
            prev_word.clear();
            continue;
        }
        if (lang == NP_LANG_VERILOG && c == '$' && i + 1 < n &&
            np_is_ident_start((unsigned char)src[i+1])) {
            size_t s = i++;
            while (i < n && np_is_ident_char((unsigned char)src[i])) i++;
            np_emit_range(out, s, i, TAG_LANG_BUILTIN);
            st.at_line_start = 0;
            prev_word.clear();
            continue;
        }
        if (lang == NP_LANG_VERILOG && c == '`' && i + 1 < n &&
            np_is_ident_start((unsigned char)src[i+1])) {
            size_t s = i++;
            while (i < n && np_is_ident_char((unsigned char)src[i])) i++;
            np_emit_range(out, s, i, TAG_LANG_DECORATOR);
            st.at_line_start = 0;
            prev_word.clear();
            continue;
        }
        if (lang == NP_LANG_TERRAFORM && c == '<' && i + 1 < n && src[i+1] == '<') {
            size_t j = i + 2;
            if (j < n && src[j] == '-') j++;
            while (j < n && (src[j] == ' ' || src[j] == '\t')) j++;
            size_t ds = j;
            while (j < n && (np_is_ident_char((unsigned char)src[j]) || src[j] == '-')) j++;
            if (j > ds && j - ds <= 32) {
                std::string delim = src.substr(ds, j - ds);
                size_t p = np_find_line_end(src, j, n);
                size_t block_end = n;
                while (p < n) {
                    size_t ls = p + 1;
                    size_t le = np_find_line_end(src, ls, n);
                    size_t q = ls;
                    while (q < le && (src[q] == ' ' || src[q] == '\t')) q++;
                    if (le - q >= delim.size() && src.compare(q, delim.size(), delim) == 0) {
                        size_t q2 = q + delim.size();
                        while (q2 < le && (src[q2] == ' ' || src[q2] == '\t' || src[q2] == '\r')) q2++;
                        if (q2 >= le) { block_end = le; break; }
                    }
                    p = le;
                }
                NpLexerState block_st = st;
                block_st.in_multi_string = 1;
                np_emit_block_with_lines(src, i, block_end, str_tag, block_st, 0, out, line_states);
                i = block_end;
                st.at_line_start = 0;
                prev_word.clear();
                continue;
            }
        }

        if (c == '\n') {
            st.at_line_start = 1;
            line_states.push_back(st);
            i++;
            continue;
        }
        if (c == ' ' || c == '\t' || c == '\r') { i++; continue; }
        if (cpp && st.at_line_start && c == '#') {
            size_t le = np_find_line_end(src, i, n);
            size_t actual_end = le;
            while (actual_end > i && src[actual_end-1] == '\r') actual_end--;
            while (actual_end > i && src[actual_end-1] == '\\' && le < n) {
                le = np_find_line_end(src, le + 1, n);
                actual_end = le;
                while (actual_end > i && src[actual_end-1] == '\r') actual_end--;
            }
            size_t q = i + 1;
            while (q < actual_end && (src[q] == ' ' || src[q] == '\t')) q++;
            size_t ws = q;
            while (q < actual_end && std::isalpha((unsigned char)src[q])) q++;
            std::string dir = src.substr(ws, q - ws);
            int fold_dir = 0;
            if (dir == "if" || dir == "ifdef" || dir == "ifndef") {
                st.preproc_depth++;
                fold_dir = 1;
                if (dir == "if") {
                    size_t r = q;
                    while (r < actual_end && (src[r] == ' ' || src[r] == '\t')) r++;
                    if (r < actual_end && src[r] == '0' &&
                        (r + 1 == actual_end || !std::isalnum((unsigned char)src[r+1]))) {
                        st.preproc_disabled++;
                    }
                }
            } else if (dir == "else" || dir == "elif") {
                if (st.preproc_disabled > 0 && st.preproc_depth > 0) st.preproc_disabled--;
                fold_dir = 2;
            } else if (dir == "endif") {
                if (st.preproc_depth > 0) st.preproc_depth--;
                if (st.preproc_disabled > 0) st.preproc_disabled--;
                fold_dir = -1;
            }
            NpLexerState block_st = st;
            np_emit_block_with_lines(src, i, actual_end, TAG_CPP_PREPROC, block_st, fold_dir, out, line_states);
            i = actual_end;
            st.at_line_start = 0;
            continue;
        }
        if (lang == NP_LANG_PYTHON && (c == '"' || c == '\'')) {
            if (i + 2 < n && src[i+1] == c && src[i+2] == c) {
                char q = (char)c;
                size_t cs = i;
                st.string_quote = q;
                st.in_multi_string = 1;
                size_t p = i + 3;
                while (p < n) {
                    if (src[p] == '\\') { p += 2; continue; }
                    if (p + 2 < n && src[p] == q && src[p+1] == q && src[p+2] == q) {
                        p += 3;
                        st.in_multi_string = 0;
                        st.string_quote = 0;
                        break;
                    }
                    p++;
                }
                NpLexerState block_st = st;
                block_st.in_multi_string = 1;
                block_st.string_quote = q;
                np_emit_block_with_lines(src, cs, p, str_tag, block_st, 0, out, line_states);
                i = p;
                st.at_line_start = 0;
                prev_word.clear();
                continue;
            }
        }
        if (lang == NP_LANG_JS && c == '`') {
            size_t cs = i++;
            st.string_quote = '`';
            st.in_multi_string = 1;
            NpLexerState block_st = st;
            while (i < n) {
                if (src[i] == '\\') { i += 2; continue; }
                if (src[i] == '`') { i++; st.in_multi_string = 0; st.string_quote = 0; break; }
                if (src[i] == '$' && i + 1 < n && src[i+1] == '{') {
                    np_emit_block_with_lines(src, cs, i + 2, str_tag, block_st, 0, out, line_states);
                    size_t expr_start = i + 2;
                    int depth = 1;
                    size_t q = expr_start;
                    while (q < n && depth > 0) {
                        if (src[q] == '{') depth++;
                        else if (src[q] == '}') { depth--; if (depth == 0) break; }
                        else if (src[q] == '"' || src[q] == '\'') {
                            char qq = src[q++];
                            while (q < n && src[q] != qq) { if (src[q] == '\\') q++; q++; }
                            if (q < n) q++;
                            continue;
                        }
                        q++;
                    }
                    if (q > expr_start) {
                        NpLexerState expr_st = np_make_initial_state(lang);
                        expr_st.at_line_start = 0;
                        std::vector<NpLexerState> dummy;
                        np_highlight_code_generic(src, expr_start, q, lang, expr_st, out, dummy);
                    }
                    if (q < n && src[q] == '}') q++;
                    i = q;
                    cs = q;
                    continue;
                }
                i++;
            }
            if (i > cs) {
                np_emit_block_with_lines(src, cs, i, str_tag, block_st, 0, out, line_states);
            }
            continue;
        }
        if (i + 1 < n && src[i] == '/' && src[i+1] == '/' &&
            lang != NP_LANG_PYTHON && lang != NP_LANG_SHELL && lang != NP_LANG_BATCH && lang != NP_LANG_SQL) {
            size_t e = np_find_line_end(src, i, n);
            while (e > i && src[e-1] == '\\' && e < n) {
                e = np_find_line_end(src, e + 1, n);
            }
            np_emit_range(out, i, e, comment_tag);
            i = e;
            continue;
        }
        if (i + 1 < n && src[i] == '-' && src[i+1] == '-' &&
            (lang == NP_LANG_SQL || lang == NP_LANG_LUA || lang == NP_LANG_VHDL)) {
            size_t e = np_find_line_end(src, i, n);
            np_emit_range(out, i, e, comment_tag);
            i = e; continue;
        }
        if (c == '#' && (lang == NP_LANG_PYTHON || lang == NP_LANG_SHELL || lang == NP_LANG_RUBY ||
                         lang == NP_LANG_R || lang == NP_LANG_PHP || lang == NP_LANG_DOCKER ||
                         lang == NP_LANG_MAKE || lang == NP_LANG_CMAKE ||
                         lang == NP_LANG_PERL || lang == NP_LANG_TERRAFORM)) {
            size_t e = np_find_line_end(src, i, n);
            np_emit_range(out, i, e, comment_tag);
            i = e; continue;
        }
        if (i + 1 < n && src[i] == '/' && src[i+1] == '*' &&
            lang != NP_LANG_PYTHON && lang != NP_LANG_SHELL && lang != NP_LANG_BATCH &&
            lang != NP_LANG_VHDL) {
            size_t close = src.find("*/", i + 2);
            size_t ce = (close == std::string::npos || close + 2 > n) ? n : close + 2;
            st.in_block_comment = 1;
            NpLexerState block_st = st;
            np_emit_block_with_lines(src, i, ce, comment_tag, block_st, 0, out, line_states);
            i = ce;
            if (close != std::string::npos && close + 2 <= n) st.in_block_comment = 0;
            continue;
        }
        if (cpp) {
            size_t raw_pos = std::string::npos;
            if (c == 'R' && i + 1 < n && src[i+1] == '"') raw_pos = i + 1;
            else if (c == 'u' && i + 3 < n && src[i+1] == '8' && src[i+2] == 'R' && src[i+3] == '"') raw_pos = i + 3;
            else if ((c == 'L' || c == 'u' || c == 'U') && i + 2 < n && src[i+1] == 'R' && src[i+2] == '"') raw_pos = i + 2;
            if (raw_pos != std::string::npos) {
                size_t ds = raw_pos + 1;
                size_t p = ds;
                while (p < n && p - ds < 16 && src[p] != '(' && src[p] != '\n' &&
                       src[p] != ' ' && src[p] != '\t' && src[p] != ')') p++;
                if (p < n && src[p] == '(') {
                    std::string delim = src.substr(ds, p - ds);
                    std::string close_seq = ")" + delim + "\"";
                    size_t close = src.find(close_seq, p + 1);
                    size_t end_pos = (close == std::string::npos || close + close_seq.size() > n)
                                     ? n : close + close_seq.size();
                    NpLexerState block_st = st;
                    block_st.in_raw_string = 1;
                    block_st.raw_delim_len = (int)std::min<size_t>(delim.size(), 15);
                    memset(block_st.raw_delim, 0, 16);
                    memcpy(block_st.raw_delim, delim.data(), block_st.raw_delim_len);
                    np_emit_block_with_lines(src, i, end_pos, str_tag, block_st, 0, out, line_states);
                    i = end_pos;
                    if (close != std::string::npos && close + close_seq.size() <= n) {
                        st.in_raw_string = 0;
                        st.raw_delim_len = 0;
                    } else {
                        st.in_raw_string = 1;
                        st.raw_delim_len = (int)std::min<size_t>(delim.size(), 15);
                        memset(st.raw_delim, 0, 16);
                        memcpy(st.raw_delim, delim.data(), st.raw_delim_len);
                    }
                    st.at_line_start = (i > 0 && src[i-1] == '\n') ? 1 : 0;
                    prev_word.clear();
                    continue;
                }
            }
        }
        if (c == '@' && (lang == NP_LANG_PYTHON || lang == NP_LANG_JS || lang == NP_LANG_JAVA || lang == NP_LANG_SWIFT)) {
            size_t j = i + 1;
            while (j < n && (np_is_ident_char((unsigned char)src[j]) || src[j] == '.')) j++;
            np_emit_range(out, i, j, TAG_LANG_DECORATOR);
            i = j; st.at_line_start = 0; prev_word.clear(); continue;
        }
        if (lang == NP_LANG_PERL && (c == '@' || c == '%') && i + 1 < n &&
            np_is_ident_start((unsigned char)src[i+1])) {
            size_t j = i + 1;
            while (j < n && np_is_ident_char((unsigned char)src[j])) j++;
            np_emit_range(out, i, j, TAG_LANG_VARIABLE);
            i = j; st.at_line_start = 0; continue;
        }
        if (c == '$' && (lang == NP_LANG_SHELL || lang == NP_LANG_PHP || lang == NP_LANG_R ||
                         lang == NP_LANG_PERL || lang == NP_LANG_MAKE || lang == NP_LANG_DOCKER ||
                         lang == NP_LANG_CMAKE || lang == NP_LANG_TERRAFORM)) {
            bool ok = false;
            size_t j = i + 1;
            if (j < n && (src[j] == '{' || src[j] == '(')) {
                char open_ch = src[j];
                char close_ch = (open_ch == '{') ? '}' : ')';
                size_t depth = 1;
                j++;
                while (j < n && src[j] != '\n') {
                    if (src[j] == open_ch) depth++;
                    else if (src[j] == close_ch) { depth--; if (depth == 0) { j++; ok = true; break; } }
                    j++;
                }
            } else {
                if (lang == NP_LANG_MAKE && j < n && strchr("@<^?*%+", src[j])) {
                    j++;
                    ok = true;
                } else {
                    while (j < n && (np_is_ident_char((unsigned char)src[j]) ||
                                     (lang == NP_LANG_PERL && src[j] == ':'))) j++;
                    ok = (j > i + 1);
                }
            }
            if (ok) {
                np_emit_range(out, i, j, TAG_LANG_VARIABLE);
                i = j; st.at_line_start = 0; continue;
            }
        }
        if (c == '%' && lang == NP_LANG_BATCH) {
            size_t j = i + 1;
            while (j < n && src[j] != '%') j++;
            if (j < n && j > i + 1) {
                np_emit_range(out, i, j + 1, TAG_LANG_VARIABLE);
                i = j + 1; st.at_line_start = 0; continue;
            }
        }
        if (c == '"' || c == '\'') {
            if (lang == NP_LANG_PERL && c == '\'') {
                size_t ss = i++;
                while (i < n && src[i] != '\'' && src[i] != '\n') {
                    if (src[i] == '\\' && i + 1 < n) i++;
                    i++;
                }
                if (i < n && src[i] == '\'') i++;
                np_emit_range(out, ss, i, str_tag);
                st.at_line_start = 0;
                prev_word.clear();
                continue;
            }
            i = np_scan_string_inline(src, i, n, (char)c, str_tag, TAG_LANG_ESCAPE, out,
                                      (lang == NP_LANG_SQL && c == '"'), false);
            st.at_line_start = 0;
            prev_word.clear();
            continue;
        }
        if (lang == NP_LANG_VERILOG && np_is_digit(c)) {
            size_t ns = i;
            size_t j = i;
            while (j < n && (np_is_digit((unsigned char)src[j]) || src[j] == '_')) j++;
            if (j < n && src[j] == '\'' && j + 1 < n &&
                (strchr("sSbBoOdDhH", src[j+1]) != nullptr)) {
                j++;
                if (j < n && (src[j] == 's' || src[j] == 'S')) j++;
                if (j < n && strchr("bBoOdDhH", src[j])) j++;
                while (j < n && (np_is_hex((unsigned char)src[j]) || src[j] == '_' ||
                                 src[j] == 'x' || src[j] == 'X' || src[j] == 'z' ||
                                 src[j] == 'Z' || src[j] == '?')) j++;
                np_emit_range(out, ns, j, num_tag);
                i = j;
                st.at_line_start = 0;
                prev_word.clear();
                continue;
            }
        }
        if (np_is_digit(c)) {
            size_t ns = i;
            i = np_scan_number(src, i, n);
            np_emit_range(out, ns, i, num_tag);
            st.at_line_start = 0;
            prev_word.clear();
            continue;
        }
        if (np_is_ident_start(c)) {
            size_t s = i;
            while (i < n && np_is_ident_char((unsigned char)src[i])) i++;
            std::string_view word(src.data() + s, i - s);
            std::string word_str(word);

            bool handled = false;
            if (ci_upper_kw) {
                std::string up = word_str;
                for (auto& ch : up) if (ch >= 'a' && ch <= 'z') ch = (char)(ch - 'a' + 'A');
                if (kw.count(up)) { np_emit_range(out, s, i, kw_tag); handled = true; }
            } else if (lang == NP_LANG_CMAKE) {
                std::string lw = np_to_lower(word_str);
                if (kw.count(lw)) { np_emit_range(out, s, i, kw_tag); handled = true; }
            } else {
                if (kw.count(word)) { np_emit_range(out, s, i, kw_tag); handled = true; }
                else if (cpp && np_type_cpp().count(word)) { np_emit_range(out, s, i, type_tag); handled = true; }
                else if (builtin_set && builtin_set->count(word)) { np_emit_range(out, s, i, type_tag); handled = true; }
                else if (type_set && type_set->count(word)) { np_emit_range(out, s, i, TAG_LANG_TYPE); handled = true; }
            }

            if (!handled) {
                size_t k = i;
                while (k < n && (src[k] == ' ' || src[k] == '\t')) k++;
                bool typed_lang = (lang == NP_LANG_SWIFT || lang == NP_LANG_GO ||
                                   lang == NP_LANG_RUST || lang == NP_LANG_VERILOG);
                bool class_prev = (prev_word == "class" || prev_word == "struct" || prev_word == "interface" ||
                    prev_word == "enum" || prev_word == "trait" || prev_word == "type" ||
                    prev_word == "protocol" || prev_word == "actor" || prev_word == "extension" ||
                    prev_word == "module" || prev_word == "package" || prev_word == "namespace");
                bool func_prev = (prev_word == "def" || prev_word == "function" || prev_word == "func" ||
                    prev_word == "fn" || prev_word == "sub" || prev_word == "task" || prev_word == "procedure");
                if (lang == NP_LANG_MAKE && k < n && src[k] == ':' && !(k + 1 < n && src[k+1] == '=')) {
                    np_emit_range(out, s, i, TAG_LANG_CLASS);
                } else if (lang == NP_LANG_MAKE && k < n &&
                           (src[k] == '=' || (src[k] == ':' && k + 1 < n && src[k+1] == '=') ||
                            ((src[k] == '+' || src[k] == '?' || src[k] == '!') && k + 1 < n && src[k+1] == '='))) {
                    np_emit_range(out, s, i, TAG_LANG_VARIABLE);
                } else if (class_prev) {
                    np_emit_range(out, s, i, cpp ? TAG_CPP_TYPE : (typed_lang ? TAG_LANG_TYPE : TAG_LANG_CLASS));
                } else if (func_prev) {
                    np_emit_range(out, s, i, TAG_LANG_FUNC);
                } else if (k < n && src[k] == '(' && prev_word != "if" && prev_word != "for" &&
                           prev_word != "while" && prev_word != "switch" && prev_word != "return" &&
                           prev_word != "sizeof" && prev_word != "catch" &&
                           prev_word != "elsif" && prev_word != "unless" && prev_word != "until" &&
                           prev_word != "elif" && prev_word != "when" && prev_word != "match") {
                    np_emit_range(out, s, i, TAG_LANG_FUNC);
                } else if (typed_lang && word.size() > 1 && word[0] >= 'A' && word[0] <= 'Z' &&
                           (word.find('_') == std::string_view::npos)) {
                    np_emit_range(out, s, i, TAG_LANG_TYPE);
                } else if (word.size() > 1 && word[0] >= 'A' && word[0] <= 'Z' &&
                           (word.find('_') == std::string_view::npos)) {
                    np_emit_range(out, s, i, cpp ? TAG_CPP_TYPE : TAG_LANG_CLASS);
                }
            }
            prev_word = word_str;
            st.at_line_start = 0;
            continue;
        }
        if (c == '{') {
            st.fold_depth++;
            np_emit_range(out, i, i + 1, TAG_LANG_PUNC, 1);
            i++; st.at_line_start = 0; continue;
        }
        if (c == '}') {
            if (st.fold_depth > 0) st.fold_depth--;
            np_emit_range(out, i, i + 1, TAG_LANG_PUNC, -1);
            i++; st.at_line_start = 0; continue;
        }

        if (strchr("+-*/%=<>!&|^~?", (char)c)) {
            size_t s = i;
            while (i < n && strchr("+-*/%=<>!&|^~?", src[i])) i++;
            np_emit_range(out, s, i, TAG_LANG_OP);
            st.at_line_start = 0; continue;
        }
        if (strchr("()[].,;:", (char)c)) {
            size_t s = i;
            while (i < n && strchr("()[].,;:", src[i])) i++;
            np_emit_range(out, s, i, TAG_LANG_PUNC);
            st.at_line_start = 0; continue;
        }

        i++;
        st.at_line_start = 0;
    }
}
static void np_highlight_html(const std::string& src, size_t scan_start, size_t scan_end,
                              NpLexerState& st, std::vector<NpRangeEx>& out,
                              std::vector<NpLexerState>& line_states) {
    size_t n = scan_end;
    size_t i = scan_start;
    while (i < n) {
        if (st.sub_lang != 0) {
            std::string close_tag = (st.sub_lang == 1) ? "</script" : "</style";
            size_t close_pos = std::string::npos;
            for (size_t p = i; p + close_tag.size() <= n; p++) {
                bool match = true;
                for (size_t k = 0; k < close_tag.size(); k++) {
                    if (std::tolower((unsigned char)src[p + k]) != close_tag[k]) {
                        match = false; break;
                    }
                }
                if (match) { close_pos = p; break; }
            }
            size_t inner_end = (close_pos == std::string::npos) ? n : close_pos;
            if (st.sub_lang == 1) {
                np_highlight_code_generic(src, i, inner_end, NP_LANG_JS, st, out, line_states);
            } else {
                np_highlight_code_generic(src, i, inner_end, NP_LANG_CSS, st, out, line_states);
            }
            i = inner_end;
            if (close_pos != std::string::npos) {
                st.sub_lang = 0;
            } else {
                break;
            }
            continue;
        }

        if (i + 3 < n && src[i]=='<' && src[i+1]=='!' && src[i+2]=='-' && src[i+3]=='-') {
            size_t e = src.find("-->", i + 4);
            e = (e == std::string::npos || e + 3 > n) ? n : e + 3;
            NpLexerState block_st = st;
            np_emit_block_with_lines(src, i, e, TAG_LANG_COMMENT, block_st, 0, out, line_states);
            i = e; continue;
        }
        if (src[i] == '&') {
            size_t j = i + 1;
            while (j < n && j - i < 12 && (std::isalnum((unsigned char)src[j]) || src[j] == '#')) j++;
            if (j < n && src[j] == ';') {
                np_emit_range(out, i, j + 1, TAG_LANG_ESCAPE);
                i = j + 1; continue;
            }
        }
        if (src[i] == '<') {
            size_t tag_start = i;
            size_t j = i + 1;
            bool closing = false;
            if (j < n && src[j] == '/') { closing = true; j++; }
            size_t name_s = j;
            while (j < n && (std::isalnum((unsigned char)src[j]) || src[j] == '-' || src[j] == ':' || src[j] == '_')) j++;
            size_t name_e = j;
            std::string tag_name = np_to_lower(src.substr(name_s, name_e - name_s));
            np_emit_range(out, tag_start, name_e, TAG_LANG_TAG);
            while (j < n && src[j] != '>') {
                if (src[j] == '"' || src[j] == '\'') {
                    j = np_scan_string_inline(src, j, n, src[j], TAG_LANG_STRING, -1, out, false, false);
                    continue;
                }
                if (std::isalpha((unsigned char)src[j]) || src[j] == '_') {
                    size_t as = j;
                    while (j < n && (std::isalnum((unsigned char)src[j]) || src[j] == '-' || src[j] == '_' || src[j] == ':')) j++;
                    np_emit_range(out, as, j, TAG_LANG_ATTRIBUTE);
                    continue;
                }
                j++;
            }
            if (j < n && src[j] == '>') {
                int f = 0;
                if (!closing && (tag_name == "script" || tag_name == "style")) f = 1;
                else if (closing && (tag_name == "script" || tag_name == "style")) f = -1;
                np_emit_range(out, j, j + 1, TAG_LANG_TAG, f);
                j++;
            }
            i = j;
            if (!closing && tag_name == "script") {
                st.sub_lang = 1;
                st.in_block_comment = 0;
                st.in_multi_string = 0;
            } else if (!closing && tag_name == "style") {
                st.sub_lang = 2;
            }
            st.at_line_start = 0;
            continue;
        }
        if (src[i] == '\n') {
            st.at_line_start = 1;
            line_states.push_back(st);
            i++;
            continue;
        }
        i++;
    }
}
static void np_highlight_markdown(const std::string& src, size_t scan_start, size_t scan_end,
                                  NpLexerState& st, std::vector<NpRangeEx>& out,
                                  std::vector<NpLexerState>& line_states) {
    size_t pos = scan_start;
    size_t n = scan_end;
    while (pos < n) {
        size_t line_end = np_find_line_end(src, pos, n);
        size_t p = pos;
        while (p < line_end && (src[p] == ' ' || src[p] == '\t')) p++;

        if (!st.in_multi_string && p + 2 < line_end &&
            ((src[p] == '`' && src[p+1] == '`' && src[p+2] == '`') ||
             (src[p] == '~' && src[p+1] == '~' && src[p+2] == '~'))) {
            st.in_multi_string = 1;
            st.string_quote = src[p];
            np_emit_range(out, p, line_end, TAG_LANG_KEYWORD);
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        if (st.in_multi_string) {
            if (p + 2 < line_end && src[p] == st.string_quote && src[p+1] == st.string_quote && src[p+2] == st.string_quote) {
                st.in_multi_string = 0;
                np_emit_range(out, p, line_end, TAG_LANG_KEYWORD);
            } else {
                np_emit_range(out, pos, line_end, TAG_LANG_STRING);
            }
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        if (p < line_end && src[p] == '#') {
            size_t q = p;
            while (q < line_end && src[q] == '#') q++;
            if (q - p <= 6 && (q == line_end || src[q] == ' ' || src[q] == '\t')) {
                np_emit_range(out, pos, line_end, TAG_LANG_HEADING);
                pos = (line_end < n) ? line_end + 1 : n;
                if (line_end < n) line_states.push_back(st);
                continue;
            }
        }
        if (p < line_end && src[p] == '>') {
            np_emit_range(out, pos, line_end, TAG_LANG_COMMENT);
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        if (p + 1 < line_end && (src[p] == '-' || src[p] == '*' || src[p] == '+') && src[p+1] == ' ') {
            np_emit_range(out, p, p + 1, TAG_LANG_KEYWORD);
        }
        size_t i = pos;
        while (i < line_end) {
            if (src[i] == '`') {
                size_t j = i + 1;
                while (j < line_end && src[j] != '`') j++;
                if (j < line_end) { np_emit_range(out, i, j + 1, TAG_LANG_STRING); i = j + 1; continue; }
            }
            if (i + 1 < line_end && src[i]=='*' && src[i+1]=='*') {
                size_t j = i + 2;
                while (j + 1 < line_end && !(src[j]=='*' && src[j+1]=='*')) j++;
                if (j + 1 < line_end) { np_emit_range(out, i, j + 2, TAG_LANG_BOLD); i = j + 2; continue; }
            }
            if (src[i] == '*' && (i + 1 < line_end && src[i+1] != '*')) {
                size_t j = i + 1;
                while (j < line_end && src[j] != '*') j++;
                if (j < line_end) { np_emit_range(out, i, j + 1, TAG_LANG_ITALIC); i = j + 1; continue; }
            }
            if (i + 7 < line_end &&
                (src.compare(i, 7, "http://") == 0 ||
                 (i + 8 < line_end && src.compare(i, 8, "https://") == 0))) {
                size_t j = i;
                while (j < line_end && src[j] != ' ' && src[j] != '\t' &&
                       src[j] != ')' && src[j] != '>' && src[j] != '"' && src[j] != '\'') j++;
                np_emit_range(out, i, j, TAG_LANG_STRING);
                i = j; continue;
            }
            i++;
        }
        pos = (line_end < n) ? line_end + 1 : n;
        if (line_end < n) line_states.push_back(st);
    }
}
static void np_highlight_css(const std::string& src, size_t scan_start, size_t scan_end,
                             NpLexerState& st, std::vector<NpRangeEx>& out,
                             std::vector<NpLexerState>& line_states) {
    size_t i = scan_start;
    size_t n = scan_end;
    while (i < n) {
        if (i + 1 < n && src[i] == '/' && src[i+1] == '*') {
            size_t e = src.find("*/", i + 2);
            e = (e == std::string::npos || e + 2 > n) ? n : e + 2;
            np_emit_block_with_lines(src, i, e, TAG_LANG_COMMENT, st, 0, out, line_states);
            i = e; continue;
        }
        if (src[i] == '"' || src[i] == '\'') {
            i = np_scan_string_inline(src, i, n, src[i], TAG_LANG_STRING, TAG_LANG_ESCAPE, out, false, false);
            continue;
        }
        if (src[i] == '{') {
            st.fold_depth++;
            np_emit_range(out, i, i + 1, TAG_LANG_PUNC, 1);
            i++; continue;
        }
        if (src[i] == '}') {
            if (st.fold_depth > 0) st.fold_depth--;
            np_emit_range(out, i, i + 1, TAG_LANG_PUNC, -1);
            i++; continue;
        }
        if (src[i] == '@') {
            size_t j = i + 1;
            while (j < n && (std::isalnum((unsigned char)src[j]) || src[j] == '-')) j++;
            np_emit_range(out, i, j, TAG_LANG_KEYWORD);
            i = j; continue;
        }
        if (src[i] == '#') {
            size_t j = i + 1;
            while (j < n && np_is_hex((unsigned char)src[j])) j++;
            if (j - i == 4 || j - i == 5 || j - i == 7 || j - i == 9) {
                np_emit_range(out, i, j, TAG_LANG_NUMBER);
                i = j; continue;
            }
            if (st.fold_depth == 0 && j > i + 1) {
                np_emit_range(out, i, j, TAG_LANG_CLASS);
                i = j; continue;
            }
        }
        if (np_is_digit((unsigned char)src[i]) ||
            (src[i] == '.' && i + 1 < n && np_is_digit((unsigned char)src[i+1]))) {
            size_t ns = i;
            i = np_scan_number(src, i, n);
            while (i < n && (std::isalpha((unsigned char)src[i]) || src[i] == '%')) i++;
            np_emit_range(out, ns, i, TAG_LANG_NUMBER);
            continue;
        }
        if (src[i] == '.' && i + 1 < n && (std::isalpha((unsigned char)src[i+1]) || src[i+1] == '-' || src[i+1] == '_')) {
            size_t j = i + 1;
            while (j < n && (std::isalnum((unsigned char)src[j]) || src[j] == '-' || src[j] == '_')) j++;
            np_emit_range(out, i, j, TAG_LANG_CLASS);
            i = j; continue;
        }
        if (std::isalpha((unsigned char)src[i]) || src[i] == '-' || src[i] == '_') {
            size_t j = i;
            while (j < n && (std::isalnum((unsigned char)src[j]) || src[j] == '-' || src[j] == '_')) j++;
            size_t k = j;
            while (k < n && (src[k] == ' ' || src[k] == '\t')) k++;
            std::string lw = np_to_lower(src.substr(i, j - i));
            if (st.fold_depth > 0 && k < n && src[k] == ':') {
                np_emit_range(out, i, j, TAG_LANG_ATTRIBUTE);
            } else if (st.fold_depth == 0) {
                np_emit_range(out, i, j, TAG_LANG_TAG);
            } else if (lw == "calc" || lw == "var" || lw == "rgb" || lw == "rgba") {
                np_emit_range(out, i, j, TAG_LANG_FUNC);
            } else if (lw == "important") {
                np_emit_range(out, i, j, TAG_LANG_KEYWORD);
            }
            i = j; continue;
        }
        if (src[i] == '\n') {
            st.at_line_start = 1;
            line_states.push_back(st);
            i++; continue;
        }
        i++;
    }
}
static void np_highlight_json(const std::string& src, size_t scan_start, size_t scan_end,
                              NpLexerState& st, std::vector<NpRangeEx>& out,
                              std::vector<NpLexerState>& line_states) {
    size_t i = scan_start;
    size_t n = scan_end;
    while (i < n) {
        if (i + 1 < n && src[i] == '/' && src[i+1] == '/') {
            size_t e = np_find_line_end(src, i, n);
            np_emit_range(out, i, e, TAG_LANG_COMMENT);
            i = e; continue;
        }
        if (i + 1 < n && src[i] == '/' && src[i+1] == '*') {
            size_t e = src.find("*/", i + 2);
            e = (e == std::string::npos || e + 2 > n) ? n : e + 2;
            np_emit_block_with_lines(src, i, e, TAG_LANG_COMMENT, st, 0, out, line_states);
            i = e; continue;
        }
        if (src[i] == '"') {
            size_t s = i, e = i + 1;
            while (e < n) {
                if (src[e] == '\\') { e += 2; continue; }
                if (src[e] == '"') { e++; break; }
                e++;
            }
            size_t k = e;
            while (k < n && (src[k] == ' ' || src[k] == '\t' || src[k] == '\r' || src[k] == '\n')) k++;
            if (k < n && src[k] == ':') np_emit_range(out, s, e, TAG_LANG_ATTRIBUTE);
            else np_emit_range(out, s, e, TAG_LANG_STRING);
            i = e; continue;
        }
        if (src[i] == '-' || np_is_digit((unsigned char)src[i])) {
            size_t j = i;
            if (src[j] == '-') j++;
            j = np_scan_number(src, j, n);
            np_emit_range(out, i, j, TAG_LANG_NUMBER);
            i = j; continue;
        }
        if (std::isalpha((unsigned char)src[i])) {
            size_t j = i;
            while (j < n && std::isalpha((unsigned char)src[j])) j++;
            std::string w = src.substr(i, j - i);
            if (w == "true" || w == "false" || w == "null")
                np_emit_range(out, i, j, TAG_LANG_KEYWORD);
            i = j; continue;
        }
        if (src[i]=='{' || src[i]=='}' || src[i]=='[' || src[i]==']' || src[i]==':' || src[i]==',') {
            int f = 0;
            if (src[i] == '{' || src[i] == '[') f = 1;
            else if (src[i] == '}' || src[i] == ']') f = -1;
            np_emit_range(out, i, i + 1, TAG_LANG_PUNC, f);
        }
        if (src[i] == '\n') {
            st.at_line_start = 1;
            line_states.push_back(st);
            i++; continue;
        }
        i++;
    }
}
static void np_highlight_yaml(const std::string& src, size_t scan_start, size_t scan_end,
                              NpLexerState& st, std::vector<NpRangeEx>& out,
                              std::vector<NpLexerState>& line_states) {
    size_t pos = scan_start;
    size_t n = scan_end;
    while (pos < n) {
        size_t line_end = np_find_line_end(src, pos, n);
        size_t p = pos;
        while (p < line_end && (src[p] == ' ' || src[p] == '\t')) p++;
        if (st.in_multi_string) {
            np_emit_range(out, pos, line_end, TAG_LANG_STRING);
            if (p < line_end && src[p] != ' ' && src[p] != '\t') st.in_multi_string = 0;
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        if (p >= line_end) {
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        if (src[p] == '#' || (src[p] == ';' && p == pos)) {
            np_emit_range(out, p, line_end, TAG_LANG_COMMENT);
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        if (src[p] == '[') {
            size_t j = p + 1;
            while (j < line_end && src[j] != ']') j++;
            if (j < line_end) {
                np_emit_range(out, p, j + 1, TAG_LANG_TAG);
                pos = (line_end < n) ? line_end + 1 : n;
                if (line_end < n) line_states.push_back(st);
                continue;
            }
        }
        if (src[p] == '-' && p + 1 < line_end && (src[p+1] == ' ' || src[p+1] == '\t')) {
            np_emit_range(out, p, p + 1, TAG_LANG_OP);
            p++;
            while (p < line_end && (src[p] == ' ' || src[p] == '\t')) p++;
        }
        size_t ks = p, ke = p;
        if (ke < line_end && (src[ke] == '"' || src[ke] == '\'')) {
            ke++;
            while (ke < line_end && src[ke] != src[ks]) ke++;
            if (ke < line_end) ke++;
        } else {
            while (ke < line_end && (std::isalnum((unsigned char)src[ke]) || src[ke] == '_' || src[ke] == '-' || src[ke] == '.')) ke++;
        }
        size_t k2 = ke;
        while (k2 < line_end && (src[k2] == ' ' || src[k2] == '\t')) k2++;
        if (ke > ks && k2 < line_end && (src[k2] == ':' || src[k2] == '=')) {
            np_emit_range(out, ks, ke, TAG_LANG_ATTRIBUTE);
            p = k2 + 1;
            while (p < line_end && (src[p] == ' ' || src[p] == '\t')) p++;
            if (p < line_end && (src[p] == '|' || src[p] == '>')) {
                np_emit_range(out, p, p + 1, TAG_LANG_KEYWORD);
                st.in_multi_string = 1;
                pos = (line_end < n) ? line_end + 1 : n;
                if (line_end < n) line_states.push_back(st);
                continue;
            }
        }
        while (p < line_end) {
            if (src[p] == '#' || src[p] == ';') {
                np_emit_range(out, p, line_end, TAG_LANG_COMMENT);
                break;
            }
            if (src[p] == '"' || src[p] == '\'') {
                p = np_scan_string_inline(src, p, line_end, src[p], TAG_LANG_STRING, TAG_LANG_ESCAPE, out, false, false);
                continue;
            }
            if (np_is_digit((unsigned char)src[p]) ||
                (src[p] == '-' && p + 1 < line_end && np_is_digit((unsigned char)src[p+1]))) {
                size_t ns = p;
                if (src[p] == '-') p++;
                p = np_scan_number(src, p, line_end);
                np_emit_range(out, ns, p, TAG_LANG_NUMBER);
                continue;
            }
            if (std::isalpha((unsigned char)src[p])) {
                size_t ws = p;
                while (p < line_end && (std::isalnum((unsigned char)src[p]) || src[p] == '_')) p++;
                std::string w = np_to_lower(src.substr(ws, p - ws));
                if (w == "true" || w == "false" || w == "null" || w == "yes" || w == "no" || w == "on" || w == "off")
                    np_emit_range(out, ws, p, TAG_LANG_KEYWORD);
                continue;
            }
            p++;
        }
        pos = (line_end < n) ? line_end + 1 : n;
        if (line_end < n) line_states.push_back(st);
    }
}

static void np_highlight_toml(const std::string& src, size_t scan_start, size_t scan_end,
                              NpLexerState& st, std::vector<NpRangeEx>& out,
                              std::vector<NpLexerState>& line_states) {
    size_t pos = scan_start;
    size_t n = scan_end;
    while (pos < n) {
        size_t line_end = np_find_line_end(src, pos, n);
        size_t p = pos;
        while (p < line_end && (src[p] == ' ' || src[p] == '\t')) p++;
        if (st.in_multi_string) {
            char q = (char)st.string_quote;
            size_t i = p;
            size_t close = std::string::npos;
            while (i + 2 < line_end) {
                if (src[i] == '\\' && q == '"') { i += 2; continue; }
                if (src[i] == q && src[i+1] == q && src[i+2] == q) { close = i; break; }
                i++;
            }
            if (close != std::string::npos) {
                np_emit_range(out, p, close + 3, TAG_LANG_STRING);
                st.in_multi_string = 0;
                st.string_quote = 0;
            } else {
                np_emit_range(out, p, line_end, TAG_LANG_STRING);
            }
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        if (p >= line_end) {
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        if (src[p] == '#') {
            np_emit_range(out, p, line_end, TAG_LANG_COMMENT);
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        if (src[p] == '[') {
            size_t j = p + 1;
            if (j < line_end && src[j] == '[') j++;
            while (j < line_end && src[j] != ']') j++;
            if (j < line_end) j++;
            if (j < line_end && src[j] == ']') j++;
            np_emit_range(out, p, j, TAG_LANG_SECTION);
            size_t k = j;
            while (k < line_end && (src[k] == ' ' || src[k] == '\t')) k++;
            if (k < line_end && src[k] == '#') np_emit_range(out, k, line_end, TAG_LANG_COMMENT);
            pos = (line_end < n) ? line_end + 1 : n;
            if (line_end < n) line_states.push_back(st);
            continue;
        }
        size_t eq = line_end;
        for (size_t k = p; k < line_end; k++) {
            if (src[k] == '=') { eq = k; break; }
            if (src[k] == '#') { eq = k; break; }
        }
        size_t key_end = eq;
        while (key_end > p && (src[key_end-1] == ' ' || src[key_end-1] == '\t')) key_end--;
        if (eq < line_end && src[eq] == '=' && key_end > p) {
            np_emit_range(out, p, key_end, TAG_LANG_ATTRIBUTE);
            np_emit_range(out, eq, eq + 1, TAG_LANG_OP);
            p = eq + 1;
        }
        while (p < line_end) {
            char ch = src[p];
            if (ch == ' ' || ch == '\t') { p++; continue; }
            if (ch == '#') { np_emit_range(out, p, line_end, TAG_LANG_COMMENT); break; }
            if (ch == '"' || ch == '\'') {
                if (p + 2 < line_end && src[p+1] == ch && src[p+2] == ch) {
                    st.in_multi_string = 1;
                    st.string_quote = ch;
                    np_emit_range(out, p, line_end, TAG_LANG_STRING);
                    break;
                }
                p = np_scan_string_inline(src, p, line_end, ch, TAG_LANG_STRING, TAG_LANG_ESCAPE,
                                          out, false, ch == '\'');
                continue;
            }
            if (np_is_digit((unsigned char)ch) ||
                (ch == '-' && p + 1 < line_end && np_is_digit((unsigned char)src[p+1]))) {
                size_t ns = p;
                if (ch == '-') p++;
                p = np_scan_number(src, p, line_end);
                while (p < line_end && (np_is_digit((unsigned char)src[p]) || np_is_hex((unsigned char)src[p]) ||
                                        src[p] == '-' || src[p] == ':' || src[p] == '.' || src[p] == '+' ||
                                        src[p] == 'Z' || src[p] == 'z' || src[p] == 'T' || src[p] == 't')) p++;
                np_emit_range(out, ns, p, TAG_LANG_NUMBER);
                continue;
            }
            if (std::isalpha((unsigned char)ch) || ch == '_') {
                size_t ws = p;
                while (p < line_end && np_is_ident_char((unsigned char)src[p])) p++;
                std::string w = np_to_lower(src.substr(ws, p - ws));
                if (w == "true" || w == "false" || w == "inf" || w == "nan")
                    np_emit_range(out, ws, p, TAG_LANG_KEYWORD);
                continue;
            }
            if (ch == '[' || ch == '{' || ch == ']' || ch == '}' || ch == ',' || ch == '.')
                np_emit_range(out, p, p + 1, TAG_LANG_PUNC);
            p++;
        }
        pos = (line_end < n) ? line_end + 1 : n;
        if (line_end < n) line_states.push_back(st);
    }
}
static void np_highlight_ini(const std::string& src, size_t scan_start, size_t scan_end,
                             NpLexerState& st, std::vector<NpRangeEx>& out,
                             std::vector<NpLexerState>& line_states) {
    size_t pos = scan_start;
    size_t n = scan_end;
    while (pos < n) {
        size_t line_end = np_find_line_end(src, pos, n);
        size_t p = pos;
        while (p < line_end && (src[p] == ' ' || src[p] == '\t')) p++;
        if (p < line_end && (src[p] == ';' || src[p] == '#')) {
            np_emit_range(out, p, line_end, TAG_LANG_COMMENT);
        } else if (p < line_end && src[p] == '[') {
            size_t j = p + 1;
            while (j < line_end && src[j] != ']') j++;
            if (j < line_end) j++;
            np_emit_range(out, p, j, TAG_LANG_SECTION);
            size_t k = j;
            while (k < line_end && (src[k] == ' ' || src[k] == '\t')) k++;
            if (k < line_end && (src[k] == ';' || src[k] == '#')) np_emit_range(out, k, line_end, TAG_LANG_COMMENT);
        } else if (p < line_end) {
            size_t sep = line_end;
            for (size_t k = p; k < line_end; k++) {
                if (src[k] == '=' || src[k] == ':') { sep = k; break; }
            }
            size_t key_end = sep;
            while (key_end > p && (src[key_end-1] == ' ' || src[key_end-1] == '\t')) key_end--;
            np_emit_range(out, p, key_end, TAG_LANG_ATTRIBUTE);
            if (sep < line_end) {
                np_emit_range(out, sep, sep + 1, TAG_LANG_OP);
                size_t q = sep + 1;
                while (q < line_end) {
                    char ch = src[q];
                    if (ch == ' ' || ch == '\t') { q++; continue; }
                    if (ch == ';' || ch == '#') { np_emit_range(out, q, line_end, TAG_LANG_COMMENT); break; }
                    if (ch == '"' || ch == '\'') {
                        q = np_scan_string_inline(src, q, line_end, ch, TAG_LANG_STRING, TAG_LANG_ESCAPE, out, false, true);
                        continue;
                    }
                    size_t vs = q;
                    while (q < line_end && src[q] != ' ' && src[q] != '\t' && src[q] != ';' &&
                           src[q] != '#' && src[q] != '"' && src[q] != '\'') q++;
                    std::string val = src.substr(vs, q - vs);
                    std::string low = np_to_lower(val);
                    if (low == "true" || low == "false" || low == "yes" || low == "no" ||
                        low == "on" || low == "off" || low == "null" || low == "none") {
                        np_emit_range(out, vs, q, TAG_LANG_KEYWORD);
                    } else if (!val.empty()) {
                        bool numeric = true;
                        for (char ch2 : val) {
                            if (!(np_is_digit((unsigned char)ch2) || ch2 == '-' || ch2 == '+' ||
                                  ch2 == '.' || ch2 == 'x' || ch2 == 'X' || np_is_hex((unsigned char)ch2))) {
                                numeric = false; break;
                            }
                        }
                        if (numeric && (np_is_digit((unsigned char)val[0]) || val[0] == '-' || val[0] == '+'))
                            np_emit_range(out, vs, q, TAG_LANG_NUMBER);
                    }
                    if (q == vs) q++;
                }
            }
        }
        pos = (line_end < n) ? line_end + 1 : n;
        if (line_end < n) line_states.push_back(st);
    }
}

static void np_highlight_diff(const std::string& src, size_t scan_start, size_t scan_end,
                              NpLexerState& st, std::vector<NpRangeEx>& out,
                              std::vector<NpLexerState>& line_states) {
    size_t pos = scan_start;
    size_t n = scan_end;
    while (pos < n) {
        size_t line_end = np_find_line_end(src, pos, n);
        if (pos < line_end) {
            char c = src[pos];
            if (c == '+') np_emit_range(out, pos, line_end, TAG_LANG_STRING);
            else if (c == '-') np_emit_range(out, pos, line_end, TAG_LANG_KEYWORD);
            else if (c == '@') np_emit_range(out, pos, line_end, TAG_LANG_HEADING);
            else if (c == '!') np_emit_range(out, pos, line_end, TAG_LANG_CLASS);
        }
        pos = (line_end < n) ? line_end + 1 : n;
        if (line_end < n) line_states.push_back(st);
    }
}

static bool np_udl_prefix_at(const std::string& src, size_t i, size_t n, const std::string& tok) {
    return !tok.empty() && i <= n && tok.size() <= n - i && src.compare(i, tok.size(), tok) == 0;
}

static void np_highlight_udl(const std::string& src, size_t scan_start, size_t scan_end,
                             const NpUdlDef& def, NpLexerState& st,
                             std::vector<NpRangeEx>& out,
                             std::vector<NpLexerState>& line_states) {
    size_t i = scan_start;
    size_t n = scan_end;
    bool has_block = !def.block_start.empty() && !def.block_end.empty();
    if (st.in_block_comment && !has_block) st.in_block_comment = 0;
    if (st.in_multi_string) {
        int si = st.string_quote - 1;
        if (!def.multiline_strings || si < 0 || si >= (int)def.string_delimiters.size()) {
            st.in_multi_string = 0;
            st.string_quote = 0;
        }
    }
    while (i < n) {
        unsigned char c = (unsigned char)src[i];
        if (st.in_block_comment) {
            size_t close = src.find(def.block_end, i);
            size_t ce = (close == std::string::npos || close + def.block_end.size() > n)
                        ? n : close + def.block_end.size();
            NpLexerState block_st = st;
            block_st.in_block_comment = 1;
            np_emit_block_with_lines(src, i, ce, TAG_LANG_COMMENT, block_st, 0, out, line_states);
            i = ce;
            if (close != std::string::npos && close + def.block_end.size() <= n)
                st.in_block_comment = 0;
            continue;
        }
        if (st.in_multi_string) {
            int si = st.string_quote - 1;
            const std::string& delim = def.string_delimiters[(size_t)si];
            size_t p = i;
            bool closed = false;
            while (p < n) {
                if (!def.escape_char.empty() && np_udl_prefix_at(src, p, n, def.escape_char)) {
                    size_t q = p + def.escape_char.size();
                    if (q < n) p = (src[q] == '\n') ? q : q + 1;
                    else p = n;
                    continue;
                }
                if (np_udl_prefix_at(src, p, n, delim)) {
                    p += delim.size();
                    closed = true;
                    break;
                }
                p++;
            }
            NpLexerState block_st = st;
            block_st.in_multi_string = 1;
            block_st.string_quote = si + 1;
            np_emit_block_with_lines(src, i, p, TAG_LANG_STRING, block_st, 0, out, line_states);
            i = p;
            if (closed) {
                st.in_multi_string = 0;
                st.string_quote = 0;
            }
            continue;
        }
        if (has_block && np_udl_prefix_at(src, i, n, def.block_start)) {
            size_t cs = i;
            i += def.block_start.size();
            size_t close = src.find(def.block_end, i);
            size_t ce = (close == std::string::npos || close + def.block_end.size() > n)
                        ? n : close + def.block_end.size();
            bool closed = close != std::string::npos && close + def.block_end.size() <= n;
            if (!closed) st.in_block_comment = 1;
            NpLexerState block_st = st;
            block_st.in_block_comment = 1;
            np_emit_block_with_lines(src, cs, ce, TAG_LANG_COMMENT, block_st, 0, out, line_states);
            i = ce;
            if (closed) st.in_block_comment = 0;
            continue;
        }
        bool matched_lc = false;
        for (const auto& lc : def.line_comments) {
            if (np_udl_prefix_at(src, i, n, lc)) {
                size_t le = np_find_line_end(src, i, n);
                np_emit_range(out, i, le, TAG_LANG_COMMENT, 0);
                i = le;
                matched_lc = true;
                break;
            }
        }
        if (matched_lc) continue;
        int sm = -1;
        for (int si = 0; si < (int)def.string_delimiters.size(); si++) {
            if (np_udl_prefix_at(src, i, n, def.string_delimiters[(size_t)si])) {
                sm = si;
                break;
            }
        }
        if (sm >= 0) {
            const std::string& delim = def.string_delimiters[(size_t)sm];
            size_t cs = i;
            size_t p = i + delim.size();
            bool closed = false;
            if (def.multiline_strings) {
                while (p < n) {
                    if (!def.escape_char.empty() && np_udl_prefix_at(src, p, n, def.escape_char)) {
                        size_t q = p + def.escape_char.size();
                        if (q < n) p = (src[q] == '\n') ? q : q + 1;
                        else p = n;
                        continue;
                    }
                    if (np_udl_prefix_at(src, p, n, delim)) {
                        p += delim.size();
                        closed = true;
                        break;
                    }
                    p++;
                }
                if (!closed) {
                    st.in_multi_string = 1;
                    st.string_quote = sm + 1;
                }
                NpLexerState block_st = st;
                block_st.in_multi_string = 1;
                block_st.string_quote = sm + 1;
                np_emit_block_with_lines(src, cs, p, TAG_LANG_STRING, block_st, 0, out, line_states);
                i = p;
                if (closed) {
                    st.in_multi_string = 0;
                    st.string_quote = 0;
                }
                continue;
            }
            while (p < n) {
                char ch = src[p];
                if (ch == '\n') break;
                if (!def.escape_char.empty() && np_udl_prefix_at(src, p, n, def.escape_char)) {
                    size_t q = p + def.escape_char.size();
                    if (q < n && src[q] != '\n') p = q + 1;
                    else p = q;
                    continue;
                }
                if (np_udl_prefix_at(src, p, n, delim)) {
                    p += delim.size();
                    closed = true;
                    break;
                }
                p++;
            }
            (void)closed;
            np_emit_range(out, cs, p, TAG_LANG_STRING, 0);
            i = p;
            continue;
        }
        if (c == '\n') {
            st.at_line_start = 1;
            line_states.push_back(st);
            i++;
            continue;
        }
        if (c == ' ' || c == '\t' || c == '\r') { i++; continue; }
        if (np_is_ident_start(c)) {
            size_t s = i;
            while (i < n && np_is_ident_char((unsigned char)src[i])) i++;
            std::string word = src.substr(s, i - s);
            std::string key = def.case_sensitive ? word : np_to_lower(word);
            int tid = -1;
            if (def.keywords_lookup.count(key)) tid = TAG_LANG_KEYWORD;
            else if (def.types_lookup.count(key)) tid = TAG_LANG_TYPE;
            else if (def.builtins_lookup.count(key)) tid = TAG_LANG_BUILTIN;
            else {
                size_t p = i;
                while (p < n && (src[p] == ' ' || src[p] == '\t')) p++;
                if (p < n && src[p] == '(') tid = TAG_LANG_FUNC;
            }
            if (tid >= 0) np_emit_range(out, s, i, tid, 0);
            st.at_line_start = 0;
            continue;
        }
        if (def.highlight_numbers && c >= '0' && c <= '9') {
            size_t s = i;
            i = np_scan_number(src, i, n);
            if (i <= s) i = s + 1;
            np_emit_range(out, s, i, TAG_LANG_NUMBER, 0);
            st.at_line_start = 0;
            continue;
        }
        const char* ops = "+-*/%=!<>&|^~?:";
        const char* puncs = "(){}[].,;";
        if (strchr(ops, (int)c)) {
            np_emit_range(out, i, i + 1, TAG_LANG_OP, 0);
            i++;
            st.at_line_start = 0;
            continue;
        }
        if (strchr(puncs, (int)c)) {
            int fold = 0;
            if (def.fold_brackets) {
                if (c == '{' || c == '[' || c == '(') fold = 1;
                else if (c == '}' || c == ']' || c == ')') fold = -1;
            }
            np_emit_range(out, i, i + 1, TAG_LANG_PUNC, fold);
            i++;
            st.at_line_start = 0;
            continue;
        }
        i++;
        st.at_line_start = 0;
    }
}

EXPORT const char* np_get_language_name(const char* filename, const char* forced_lang) {
    std::string fn = filename ? filename : "";
    std::string fl = forced_lang ? forced_lang : "";
    if (const NpUdlDef* udl = np_udl_resolve(fn, fl)) return udl->display.c_str();
    switch (np_detect_lang(fn, fl)) {
        case NP_LANG_CPP: return "C++";
        case NP_LANG_PYTHON: return "Python";
        case NP_LANG_JS: return "JavaScript/TypeScript";
        case NP_LANG_JAVA: return "Java/C#/Kotlin/Scala/Groovy";
        case NP_LANG_SWIFT: return "Swift";
        case NP_LANG_GO: return "Go";
        case NP_LANG_RUST: return "Rust";
        case NP_LANG_PHP: return "PHP";
        case NP_LANG_RUBY: return "Ruby";
        case NP_LANG_LUA: return "Lua";
        case NP_LANG_R: return "R";
        case NP_LANG_SQL: return "SQL";
        case NP_LANG_SHELL: return "Shell";
        case NP_LANG_BATCH: return "Batch/PowerShell";
        case NP_LANG_HTML: return "HTML/XML";
        case NP_LANG_CSS: return "CSS";
        case NP_LANG_JSON: return "JSON";
        case NP_LANG_YAML: return "YAML";
        case NP_LANG_TOML: return "TOML";
        case NP_LANG_INI: return "INI/Config";
        case NP_LANG_MARKDOWN: return "Markdown";
        case NP_LANG_DIFF: return "Diff";
        case NP_LANG_DOCKER: return "Dockerfile";
        case NP_LANG_MAKE: return "Makefile";
        case NP_LANG_CMAKE: return "CMake";
        case NP_LANG_PERL: return "Perl";
        case NP_LANG_VERILOG: return "Verilog/SystemVerilog";
        case NP_LANG_VHDL: return "VHDL";
        case NP_LANG_TERRAFORM: return "Terraform/HCL";
        default: return "Text";
    }
}

EXPORT int np_language_capabilities(const char* filename, const char* forced_lang) {
    std::string fn = filename ? filename : "";
    std::string fl = forced_lang ? forced_lang : "";
    if (np_udl_resolve(fn, fl)) return 1 | 4;
    std::string lfl = np_to_lower(fl);
    if (lfl == "auto" || lfl == "auto (by file extension)" || lfl == "text_only") fl.clear();
    NpLangId lang = np_detect_lang(fn, fl);
    if (lang == NP_LANG_TEXT) return 0;
    int mask = 1;
    if (lang != NP_LANG_MARKDOWN && lang != NP_LANG_DIFF) mask |= 4;
    switch (lang) {
        case NP_LANG_CPP:
        case NP_LANG_PYTHON:
        case NP_LANG_JS:
        case NP_LANG_JAVA:
        case NP_LANG_SWIFT:
        case NP_LANG_GO:
        case NP_LANG_RUST:
        case NP_LANG_PHP:
        case NP_LANG_RUBY:
        case NP_LANG_LUA:
        case NP_LANG_SHELL:
        case NP_LANG_BATCH:
            mask |= 2;
            break;
        default:
            break;
    }
    return mask;
}

static void np_run_syntax_highlighter(const std::string& src, NpLangId lang, NpLexerState& st,
                                      std::vector<NpRangeEx>& ranges,
                                      std::vector<NpLexerState>& line_states) {
    if (lang == NP_LANG_TEXT) return;
    size_t n = src.size();
    switch (lang) {
        case NP_LANG_HTML:
            np_highlight_html(src, 0, n, st, ranges, line_states);
            break;
        case NP_LANG_MARKDOWN:
            np_highlight_markdown(src, 0, n, st, ranges, line_states);
            break;
        case NP_LANG_CSS:
            np_highlight_css(src, 0, n, st, ranges, line_states);
            break;
        case NP_LANG_JSON:
            np_highlight_json(src, 0, n, st, ranges, line_states);
            break;
        case NP_LANG_YAML:
            np_highlight_yaml(src, 0, n, st, ranges, line_states);
            break;
        case NP_LANG_TOML:
            np_highlight_toml(src, 0, n, st, ranges, line_states);
            break;
        case NP_LANG_INI:
            np_highlight_ini(src, 0, n, st, ranges, line_states);
            break;
        case NP_LANG_DIFF:
            np_highlight_diff(src, 0, n, st, ranges, line_states);
            break;
        default:
            np_highlight_code_generic(src, 0, n, lang, st, ranges, line_states);
            break;
    }
}

EXPORT int* np_syntax_highlight_partial(
    const char* text,
    const NpLexerState* start_state,
    const char* filename,
    const char* forced_lang,
    NpLexerState* out_states,
    int out_states_cap,
    NpLexerState* out_end_state,
    int* out_line_count,
    int* out_count)
{
    if (out_count) *out_count = 0;
    if (out_line_count) *out_line_count = 0;
    if (!text || !start_state) return nullptr;
    std::string full_src(text);
    size_t scan_end = full_src.size();
    if (out_states && out_states_cap > 0) {
        int seen = 0;
        for (size_t i = 0; i < full_src.size(); i++) {
            if (full_src[i] == '\n') {
                seen++;
                if (seen >= out_states_cap) {
                    scan_end = i + 1;
                    break;
                }
            }
        }
    }
    std::string src = (scan_end == full_src.size()) ? full_src : full_src.substr(0, scan_end);

    std::string fn = filename ? filename : "";
    std::string fl = forced_lang ? forced_lang : "";
    const NpUdlDef* udl = np_udl_resolve(fn, fl);
    NpLangId lang = udl ? NP_LANG_TEXT : np_detect_lang(fn, fl);
    if (!udl && lang == NP_LANG_TEXT) {
        if (out_end_state) *out_end_state = *start_state;
        return nullptr;
    }

    NpLexerState st = *start_state;
    std::vector<NpRangeEx> ranges;
    std::vector<NpLexerState> line_states;
    if (udl) {
        st.lang_id = 0;
        if (!(st.in_block_comment || st.in_multi_string))
            st.at_line_start = 1;
        np_highlight_udl(src, 0, src.size(), *udl, st, ranges, line_states);
    } else {
        st.lang_id = (int)lang;
        if (!(st.in_block_comment || st.in_raw_string || st.in_multi_string))
            st.at_line_start = 1;
        np_run_syntax_highlighter(src, lang, st, ranges, line_states);
    }

    if (out_end_state) *out_end_state = st;

    int push_count = (int)line_states.size();
    if (out_line_count) *out_line_count = push_count;
    if (out_states && out_states_cap > 0) {
        int copy_n = std::min(push_count, out_states_cap);
        for (int i = 0; i < copy_n; i++) out_states[i] = line_states[i];
    }

    if (ranges.empty()) return nullptr;

    std::vector<int> idx = build_char_index(src);
    std::vector<int> out;
    out.reserve(ranges.size() * 4);
    for (const auto& r : ranges) {
        if (r.start >= r.end || r.end > src.size()) continue;
        int cs = idx[r.start];
        int ce = idx[r.end];
        if (ce > cs) {
            out.push_back(cs);
            out.push_back(ce);
            out.push_back(r.tag);
            out.push_back(r.fold);
        }
    }
    if (out.empty()) return nullptr;
    *out_count = (int)out.size();
    int* res = (int*)malloc(out.size() * sizeof(int));
    if (!res) { *out_count = 0; return nullptr; }
    memcpy(res, out.data(), out.size() * sizeof(int));
    return res;
}

EXPORT int* np_syntax_highlight(const char* text, const char* filename, const char* forced_lang, int* out_count) {
    *out_count = 0;
    if (!text) return nullptr;
    std::string src(text);
    std::string fn = filename ? filename : "";
    std::string fl = forced_lang ? forced_lang : "";
    const NpUdlDef* udl = np_udl_resolve(fn, fl);
    NpLangId lang = udl ? NP_LANG_TEXT : np_detect_lang(fn, fl);
    if (!udl && lang == NP_LANG_TEXT) return nullptr;

    NpLexerState st = np_make_initial_state(udl ? 0 : (int)lang);
    NpLexerState end_st{};
    int line_count = 0;
    int count4 = 0;
    int* res4 = np_syntax_highlight_partial(
        text, &st, filename, forced_lang,
        nullptr, 0, &end_st, &line_count, &count4
    );
    if (!res4) return nullptr;

    int n4 = count4 / 4;
    std::vector<int> out3;
    out3.reserve(n4 * 3);
    for (int i = 0; i < n4; i++) {
        out3.push_back(res4[i * 4]);
        out3.push_back(res4[i * 4 + 1]);
        out3.push_back(res4[i * 4 + 2]);
    }
    free(res4);
    *out_count = (int)out3.size();
    int* res3 = (int*)malloc(out3.size() * sizeof(int));
    if (!res3) { *out_count = 0; return nullptr; }
    memcpy(res3, out3.data(), out3.size() * sizeof(int));
    return res3;
}

static inline unsigned char np_ascii_lower(unsigned char c) {
    return (c >= 'A' && c <= 'Z') ? (unsigned char)(c - 'A' + 'a') : c;
}

static bool np_is_ascii_only(const std::string& s) {
    for (size_t i = 0; i < s.size(); i++) if ((unsigned char)s[i] >= 0x80) return false;
    return true;
}

static std::vector<std::pair<size_t, size_t>> np_literal_matches(const std::string& src, const std::string& pat, bool match_case) {
    std::vector<std::pair<size_t, size_t>> res;
    if (pat.empty() || pat.size() > src.size()) return res;
    if (match_case) {
        size_t pos = 0;
        while ((pos = src.find(pat, pos)) != std::string::npos) {
            res.push_back({pos, pos + pat.size()});
            pos += pat.size();
        }
        return res;
    }
    size_t n = src.size(), m = pat.size();
    unsigned char p0 = np_ascii_lower((unsigned char)pat[0]);
    const char* sd = src.data();
    const char* pd = pat.data();
    size_t limit = n - m;
    for (size_t i = 0; i <= limit; ) {
        if (np_ascii_lower((unsigned char)sd[i]) != p0) { i++; continue; }
        bool ok = true;
        for (size_t j = 1; j < m; j++) {
            if (np_ascii_lower((unsigned char)sd[i + j]) != np_ascii_lower((unsigned char)pd[j])) { ok = false; break; }
        }
        if (ok) { res.push_back({i, i + m}); i += m; }
        else i++;
    }
    return res;
}

static void np_regex_matches_re(const char* data, size_t len, const std::regex& re,
                                std::vector<std::pair<size_t, size_t>>& res) {
    const char* endp = data + len;
    for (std::regex_iterator<const char*> it(data, endp, re), end; it != end; ++it) {
        if (it->length() == 0) continue;
        size_t s = (size_t)it->position();
        res.push_back({s, s + (size_t)it->length()});
    }
}

static bool np_compile_regex(const std::string& pat, bool match_case, std::regex& re) {
    auto flags = std::regex::ECMAScript | std::regex::optimize;
    if (!match_case) flags |= std::regex::icase;
    try { re.assign(pat, flags); } catch (...) { return false; }
    return true;
}

static bool np_collect_matches(const std::string& src, const std::string& pat, bool use_regex,
                               bool match_case, std::vector<std::pair<size_t, size_t>>& ms) {
    if (use_regex) {
        std::regex re;
        if (!np_compile_regex(pat, match_case, re)) return false;
        try { np_regex_matches_re(src.data(), src.size(), re, ms); } catch (...) { return false; }
    } else {
        ms = np_literal_matches(src, pat, match_case);
    }
    return true;
}

struct NpFindSession {
    std::vector<int> ranges;
    std::vector<int> line_starts;
    int total_chars;
};

static void np_build_line_starts(const std::string& s, std::vector<int>& starts, int* out_total) {
    starts.clear();
    starts.push_back(0);
    int cc = 0;
    size_t k = 0;
    while (k < s.size()) {
        unsigned char c = (unsigned char)s[k];
        size_t n = 1;
        if ((c & 0x80) == 0) n = 1;
        else if ((c & 0xE0) == 0xC0) n = 2;
        else if ((c & 0xF0) == 0xE0) n = 3;
        else if ((c & 0xF8) == 0xF0) n = 4;
        else n = 1;
        bool ok = k + n <= s.size();
        if (ok && n > 1) {
            for (size_t j = 1; j < n; j++) {
                if (((unsigned char)s[k + j] & 0xC0) != 0x80) { ok = false; break; }
            }
        }
        if (!ok) n = 1;
        if (c == '\n') starts.push_back(cc + 1);
        ++cc;
        k += n;
    }
    if (out_total) *out_total = cc;
}

static int np_find_line_offset(const NpFindSession* s, int line, int col) {
    if (!s || s->line_starts.empty()) return 0;
    if (line < 1) line = 1;
    if (line > (int)s->line_starts.size()) return s->total_chars;
    int base = s->line_starts[line - 1];
    int end = (line < (int)s->line_starts.size()) ? s->line_starts[line] - 1 : s->total_chars;
    if (end < base) end = base;
    long long off = (long long)base + (col > 0 ? col : 0);
    if (off > end) off = end;
    if (off > s->total_chars) off = s->total_chars;
    return (int)off;
}

static void np_find_offset_cell(const NpFindSession* s, int off, int* out_line, int* out_col) {
    int total = (int)s->line_starts.size();
    if (off <= 0) { *out_line = 1; *out_col = 0; return; }
    if (off >= s->total_chars) {
        *out_line = total;
        *out_col = s->total_chars - s->line_starts[total - 1];
        return;
    }
    auto it = std::upper_bound(s->line_starts.begin(), s->line_starts.end(), off);
    int idx = (int)(it - s->line_starts.begin()) - 1;
    if (idx < 0) idx = 0;
    if (idx >= total) idx = total - 1;
    *out_line = idx + 1;
    *out_col = off - s->line_starts[idx];
}

EXPORT int* np_find_all(const char* text, const char* pattern, int use_regex, int match_case, int* out_count) {
    *out_count = 0;
    if (!text || !pattern || !*pattern) return nullptr;
    std::string src(text), pat(pattern);
    std::vector<std::pair<size_t, size_t>> ms;
    if (!np_collect_matches(src, pat, use_regex != 0, match_case != 0, ms)) return nullptr;
    if (ms.empty()) {
        int* r = (int*)malloc(sizeof(int));
        if (r) *r = 0;
        return r;
    }
    bool ascii = np_is_ascii_only(src);
    std::vector<int> idx;
    if (!ascii) idx = build_char_index(src);
    std::vector<int> out;
    out.reserve(ms.size() * 2);
    for (const auto& m : ms) {
        out.push_back(ascii ? (int)m.first : idx[m.first]);
        out.push_back(ascii ? (int)m.second : idx[m.second]);
    }
    *out_count = (int)out.size();
    int* r = (int*)malloc(out.size() * sizeof(int));
    if (!r) { *out_count = 0; return nullptr; }
    memcpy(r, out.data(), out.size() * sizeof(int));
    return r;
}

EXPORT void* np_find_session_create(const char* text, const char* pattern, int use_regex, int match_case) {
    if (!text || !pattern || !*pattern) return nullptr;
    std::string src(text), pat(pattern);
    std::vector<std::pair<size_t, size_t>> ms;
    if (!np_collect_matches(src, pat, use_regex != 0, match_case != 0, ms)) return nullptr;
    NpFindSession* s = new NpFindSession();
    bool ascii = np_is_ascii_only(src);
    std::vector<int> idx;
    if (!ascii) idx = build_char_index(src);
    s->ranges.reserve(ms.size() * 2);
    for (const auto& m : ms) {
        s->ranges.push_back(ascii ? (int)m.first : idx[m.first]);
        s->ranges.push_back(ascii ? (int)m.second : idx[m.second]);
    }
    np_build_line_starts(src, s->line_starts, &s->total_chars);
    return s;
}

EXPORT int* np_find_session_ranges(void* handle, int* out_count) {
    *out_count = 0;
    NpFindSession* s = (NpFindSession*)handle;
    if (!s || s->ranges.empty()) return nullptr;
    size_t bytes = s->ranges.size() * sizeof(int);
    int* out = (int*)malloc(bytes);
    if (!out) return nullptr;
    memcpy(out, s->ranges.data(), bytes);
    *out_count = (int)s->ranges.size();
    return out;
}

EXPORT int* np_find_session_visible(void* handle, int start_line, int start_col,
                                    int end_line, int end_col, int max_results, int* out_count) {
    *out_count = 0;
    NpFindSession* s = (NpFindSession*)handle;
    if (!s || s->ranges.empty()) return nullptr;
    int lo = np_find_line_offset(s, start_line, start_col);
    int hi = np_find_line_offset(s, end_line, end_col);
    if (hi < lo) std::swap(lo, hi);
    lo = std::max(0, lo - 512);
    hi += 512;
    size_t n = s->ranges.size() / 2;
    size_t left = 0, right = n;
    while (left < right) {
        size_t mid = left + (right - left) / 2;
        if (s->ranges[mid * 2 + 1] <= lo) left = mid + 1;
        else right = mid;
    }
    int limit = max_results > 0 ? max_results : 5000;
    std::vector<int> out;
    out.reserve(std::min((size_t)limit, (size_t)256) * 2);
    for (size_t i = left; i < n && (int)(out.size() / 2) < limit; i++) {
        int rs = s->ranges[i * 2];
        int re = s->ranges[i * 2 + 1];
        if (rs > hi) break;
        out.push_back(rs);
        out.push_back(re);
    }
    if (out.empty()) return nullptr;
    int* res = (int*)malloc(out.size() * sizeof(int));
    if (!res) return nullptr;
    memcpy(res, out.data(), out.size() * sizeof(int));
    *out_count = (int)out.size();
    return res;
}

EXPORT int* np_find_session_visible_cells(void* handle, int start_line, int start_col,
                                          int end_line, int end_col, int max_results, int* out_count) {
    *out_count = 0;
    NpFindSession* s = (NpFindSession*)handle;
    if (!s || s->ranges.empty()) return nullptr;
    int lo = np_find_line_offset(s, start_line, start_col);
    int hi = np_find_line_offset(s, end_line, end_col);
    if (hi < lo) std::swap(lo, hi);
    lo = std::max(0, lo - 512);
    hi += 512;
    size_t n = s->ranges.size() / 2;
    size_t left = 0, right = n;
    while (left < right) {
        size_t mid = left + (right - left) / 2;
        if (s->ranges[mid * 2 + 1] <= lo) left = mid + 1;
        else right = mid;
    }
    int limit = max_results > 0 ? max_results : 5000;
    std::vector<int> out;
    out.reserve(std::min((size_t)limit, (size_t)256) * 4);
    for (size_t i = left; i < n && (int)(out.size() / 4) < limit; i++) {
        int rs = s->ranges[i * 2];
        int re = s->ranges[i * 2 + 1];
        if (rs > hi) break;
        int sl = 1, sc = 0, el = 1, ec = 0;
        np_find_offset_cell(s, rs, &sl, &sc);
        np_find_offset_cell(s, re, &el, &ec);
        out.push_back(sl);
        out.push_back(sc);
        out.push_back(el);
        out.push_back(ec);
    }
    if (out.empty()) return nullptr;
    int* res = (int*)malloc(out.size() * sizeof(int));
    if (!res) return nullptr;
    memcpy(res, out.data(), out.size() * sizeof(int));
    *out_count = (int)out.size();
    return res;
}

EXPORT void np_find_session_destroy(void* handle) {
    delete (NpFindSession*)handle;
}

template <typename Iter>
static void np_expand_replacement(const std::string& repl, const std::match_results<Iter>& m, std::string& out) {
    bool case_upper = false;
    bool case_lower = false;
    bool next_upper = false;
    bool next_lower = false;

    auto emit_char = [&](char ch) {
        unsigned char uc = (unsigned char)ch;
        if (next_upper) {
            if (uc >= 'a' && uc <= 'z') ch = (char)(uc - 'a' + 'A');
            next_upper = false;
            next_lower = false;
        } else if (next_lower) {
            if (uc >= 'A' && uc <= 'Z') ch = (char)(uc - 'A' + 'a');
            next_lower = false;
            next_upper = false;
        } else if (case_upper) {
            if (uc >= 'a' && uc <= 'z') ch = (char)(uc - 'a' + 'A');
        } else if (case_lower) {
            if (uc >= 'A' && uc <= 'Z') ch = (char)(uc - 'A' + 'a');
        }
        out += ch;
    };
    auto emit_string = [&](const std::string& s) {
        for (char ch : s) emit_char(ch);
    };
    auto emit_iter = [&](Iter first, Iter last) {
        for (Iter p = first; p != last; ++p) emit_char(*p);
    };

    for (size_t i = 0; i < repl.size(); i++) {
        char c = repl[i];
        if ((c == '$' || c == '\\') && i + 1 < repl.size()) {
            char nx = repl[i + 1];
            if (c == '\\') {
                if (nx == 'U') { case_upper = true; case_lower = false; i++; continue; }
                if (nx == 'L') { case_lower = true; case_upper = false; i++; continue; }
                if (nx == 'u') { next_upper = true; next_lower = false; i++; continue; }
                if (nx == 'l') { next_lower = true; next_upper = false; i++; continue; }
                if (nx == 'E') { case_upper = false; case_lower = false; next_upper = false; next_lower = false; i++; continue; }
            }
            if (nx == '$') { emit_char('$'); i++; continue; }
            if (c == '$' && nx == '&') { emit_string(m[0].str()); i++; continue; }
            if (nx >= '0' && nx <= '9') {
                size_t gi = (size_t)(nx - '0');
                if (gi < m.size() && m[gi].matched) emit_iter(m[gi].first, m[gi].second);
                i++; continue;
            }
            if (c == '\\' && (nx == 'n' || nx == 't' || nx == 'r')) {
                emit_char((nx == 'n') ? '\n' : (nx == 't' ? '\t' : '\r'));
                i++; continue;
            }
            if (c == '\\' && nx == '\\') { emit_char('\\'); i++; continue; }
        }
        emit_char(c);
    }
}

EXPORT char* np_replace_all(const char* text, const char* pattern, const char* replacement,
                            int use_regex, int match_case, int* out_count, int* out_len) {
    if (out_count) *out_count = 0;
    if (out_len) *out_len = 0;
    if (!text || !pattern || !*pattern) return nullptr;
    std::string src(text), pat(pattern), repl(replacement ? replacement : "");
    std::string res;
    res.reserve(src.size());
    int count = 0;
    if (!use_regex) {
        auto ms = np_literal_matches(src, pat, match_case != 0);
        size_t pos = 0;
        for (const auto& m : ms) {
            res.append(src, pos, m.first - pos);
            res += repl;
            pos = m.second;
            count++;
        }
        res.append(src, pos, std::string::npos);
    } else {
        std::regex re;
        if (!np_compile_regex(pat, match_case != 0, re)) return nullptr;
        try {
            const char* base = src.data();
            size_t last = 0;
            for (std::regex_iterator<const char*> it(base, base + src.size(), re), end; it != end; ++it) {
                if (it->length() == 0) continue;
                size_t s = (size_t)it->position();
                size_t e = s + (size_t)it->length();
                if (s < last) continue;
                res.append(src, last, s - last);
                np_expand_replacement(repl, *it, res);
                last = e;
                count++;
            }
            res.append(src, last, std::string::npos);
        } catch (...) { return nullptr; }
    }
    if (out_count) *out_count = count;
    return dup_string(res, out_len);
}

static std::string np_json_escape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 16);
    for (size_t i = 0; i < s.size(); i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == '"') out += "\\\"";
        else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) {
            static const char* hex = "0123456789abcdef";
            out += "\\u00";
            out += hex[(c >> 4) & 0xF];
            out += hex[c & 0xF];
        } else out += (char)c;
    }
    return out;
}

static std::string np_to_lower_str(const std::string& s) {
    std::string r = s;
    for (size_t i = 0; i < r.size(); i++) r[i] = (char)std::tolower((unsigned char)r[i]);
    return r;
}

struct NpSymTok {
    std::string s;
    int line;
    bool ident;
};

struct NpSymItem {
    std::string name;
    std::string kind;
    std::string detail;
    int line;
    int depth;
};

enum NpSymFamily {
    NP_SF_NONE = 0,
    NP_SF_CPP,
    NP_SF_JS,
    NP_SF_JAVA,
    NP_SF_SWIFT,
    NP_SF_RUST,
    NP_SF_PHP,
    NP_SF_GO
};

static bool np_sym_ident_start(unsigned char c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_';
}

static bool np_sym_ident_char(unsigned char c) {
    return np_sym_ident_start(c) || (c >= '0' && c <= '9');
}

static NpSymFamily np_sym_family(NpLangId lang) {
    switch (lang) {
        case NP_LANG_CPP: return NP_SF_CPP;
        case NP_LANG_JS: return NP_SF_JS;
        case NP_LANG_JAVA: return NP_SF_JAVA;
        case NP_LANG_SWIFT: return NP_SF_SWIFT;
        case NP_LANG_RUST: return NP_SF_RUST;
        case NP_LANG_PHP: return NP_SF_PHP;
        case NP_LANG_GO: return NP_SF_GO;
        default: return NP_SF_NONE;
    }
}

static std::vector<std::string> np_sym_split_lines(const std::string& src) {
    std::vector<std::string> lines;
    size_t pos = 0;
    while (pos <= src.size()) {
        size_t e = src.find('\n', pos);
        if (e == std::string::npos) {
            std::string line = src.substr(pos);
            if (!line.empty() && line.back() == '\r') line.pop_back();
            lines.push_back(line);
            break;
        }
        std::string line = src.substr(pos, e - pos);
        if (!line.empty() && line.back() == '\r') line.pop_back();
        lines.push_back(line);
        pos = e + 1;
    }
    return lines;
}

static std::vector<NpSymTok> np_sym_lex(const std::string& src, NpSymFamily fam) {
    std::vector<NpSymTok> out;
    size_t i = 0, n = src.size();
    int line = 1;
    bool line_start = true;
    auto last_allows_regex = [&]() -> bool {
        if (out.empty()) return true;
        const NpSymTok& back = out.back();
        if (back.ident) {
            std::string lw = np_to_lower_str(back.s);
            return lw == "return" || lw == "case" || lw == "throw" || lw == "typeof" ||
                   lw == "instanceof" || lw == "in" || lw == "of" || lw == "new" ||
                   lw == "delete" || lw == "void" || lw == "await" || lw == "yield" ||
                   lw == "else" || lw == "do";
        }
        const std::string& p = back.s;
        return p == "(" || p == "[" || p == "{" || p == "," || p == ";" || p == ":" ||
               p == "=" || p == "==" || p == "!=" || p == "=>" || p == "!" || p == "&&" ||
               p == "||" || p == "?" || p == "+" || p == "-" || p == "*" || p == "%" ||
               p == "&" || p == "|" || p == "^" || p == "~" || p == "<" || p == ">";
    };
    while (i < n) {
        unsigned char c = (unsigned char)src[i];
        if (c == '\r') { i++; continue; }
        if (c == '\n') { line++; line_start = true; i++; continue; }
        if (c == ' ' || c == '\t' || c == '\f' || c == '\v') { i++; continue; }
        if (line_start && c == '#') {
            if (fam == NP_SF_CPP || fam == NP_SF_PHP || fam == NP_SF_JAVA) {
                while (i < n && src[i] != '\n') i++;
                continue;
            }
        }
        line_start = false;
        if (c == '/' && i + 1 < n && src[i + 1] == '/') {
            while (i < n && src[i] != '\n') i++;
            continue;
        }
        if (c == '/' && i + 1 < n && src[i + 1] == '*') {
            i += 2;
            while (i + 1 < n && !(src[i] == '*' && src[i + 1] == '/')) {
                if (src[i] == '\n') line++;
                i++;
            }
            if (i + 1 < n) i += 2; else i = n;
            continue;
        }
        if (fam == NP_SF_PHP && c == '#') {
            while (i < n && src[i] != '\n') i++;
            continue;
        }
        if (fam == NP_SF_JS && c == '/' && last_allows_regex()) {
            size_t j = i + 1;
            bool in_class = false, ok = false;
            while (j < n) {
                char ch = src[j];
                if (ch == '\n' || ch == '\r') break;
                if (ch == '\\') { j += 2; continue; }
                if (ch == '[') in_class = true;
                else if (ch == ']') in_class = false;
                else if (ch == '/' && !in_class) { j++; ok = true; break; }
                j++;
            }
            if (ok) {
                while (j < n && ((src[j] >= 'a' && src[j] <= 'z') || (src[j] >= 'A' && src[j] <= 'Z'))) j++;
                i = j;
                continue;
            }
        }
        if (fam == NP_SF_CPP && c == 'R' && i + 1 < n && src[i + 1] == '"') {
            size_t j = i + 2;
            std::string delim;
            while (j < n && src[j] != '(' && src[j] != '\n' && delim.size() <= 16) {
                delim += src[j];
                j++;
            }
            if (j < n && src[j] == '(') {
                std::string endmark = ")" + delim + "\"";
                size_t pos = src.find(endmark, j + 1);
                if (pos != std::string::npos) {
                    for (size_t k = i; k < pos + endmark.size() && k < n; k++) {
                        if (src[k] == '\n') line++;
                    }
                    i = pos + endmark.size();
                    continue;
                }
            }
        }
        if ((fam == NP_SF_JS || fam == NP_SF_GO) && c == '`') {
            i++;
            while (i < n) {
                if (src[i] == '\\' && fam == NP_SF_JS) { i += 2; continue; }
                if (src[i] == '`') { i++; break; }
                if (src[i] == '\n') line++;
                i++;
            }
            continue;
        }
        if (c == '"' || (c == '\'' && fam != NP_SF_RUST)) {
            char q = (char)c;
            i++;
            while (i < n) {
                if (src[i] == '\\') {
                    if (i + 1 < n && src[i + 1] == '\n') line++;
                    i += 2;
                    continue;
                }
                if (src[i] == q) { i++; break; }
                if (src[i] == '\n') { line++; break; }
                i++;
            }
            continue;
        }
        if (fam == NP_SF_RUST && c == '\'') {
            if (i + 2 < n && src[i + 2] == '\'' && src[i + 1] != '\\') { i += 3; continue; }
            if (i + 3 < n && src[i + 1] == '\\' && src[i + 3] == '\'') { i += 4; continue; }
            out.push_back({"'", line, false});
            i++;
            continue;
        }
        if (np_sym_ident_start(c) || c >= 0x80) {
            size_t j = i;
            while (j < n && (np_sym_ident_char((unsigned char)src[j]) || (unsigned char)src[j] >= 0x80)) j++;
            out.push_back({src.substr(i, j - i), line, true});
            i = j;
            continue;
        }
        if (c >= '0' && c <= '9') {
            size_t j = i;
            while (j < n && (std::isalnum((unsigned char)src[j]) || src[j] == '_' || src[j] == '.')) j++;
            i = j;
            continue;
        }
        if (i + 1 < n) {
            char a = src[i], b = src[i + 1];
            if ((a == '=' && b == '>') || (a == ':' && b == ':') || (a == '-' && b == '>') ||
                (a == '=' && b == '=') || (a == '!' && b == '=') || (a == '<' && b == '=') ||
                (a == '>' && b == '=') || (a == '+' && b == '=') || (a == '-' && b == '=') ||
                (a == '*' && b == '=') || (a == '/' && b == '=') || (a == '%' && b == '=') ||
                (a == '&' && b == '&') || (a == '|' && b == '|') || (a == '+' && b == '+') ||
                (a == '-' && b == '-')) {
                out.push_back({std::string() + a + b, line, false});
                i += 2;
                continue;
            }
        }
        out.push_back({std::string(1, (char)c), line, false});
        i++;
    }
    return out;
}

static void np_sym_preprocess(std::vector<NpSymTok>& t, NpSymFamily fam) {
    bool changed = true;
    while (changed && !t.empty()) {
        changed = false;
        if (t.size() >= 2 && t[0].ident && t[1].s == ":") {
            std::string lw = np_to_lower_str(t[0].s);
            if (lw == "public" || lw == "private" || lw == "protected" || lw == "signals" ||
                lw == "slots" || lw == "q_signals" || lw == "q_slots") {
                t.erase(t.begin(), t.begin() + 2);
                changed = true;
                continue;
            }
        }
        if (!t.empty() && t[0].s == "@") {
            size_t k = 1;
            if (k < t.size() && t[k].ident) k++;
            while (k + 1 < t.size() && t[k].s == "." && t[k + 1].ident) k += 2;
            if (k < t.size() && t[k].s == "(") {
                int d = 0;
                size_t j = k;
                for (; j < t.size(); j++) {
                    if (t[j].s == "(") d++;
                    else if (t[j].s == ")") { d--; if (d == 0) { j++; break; } }
                }
                if (d == 0) k = j;
            }
            t.erase(t.begin(), t.begin() + k);
            changed = true;
            continue;
        }
        if (!t.empty() && (t[0].s == "[" || (t[0].s == "#" && t.size() > 1 && t[1].s == "["))) {
            size_t k = (t[0].s == "#") ? 1 : 0;
            if (k < t.size() && t[k].s == "[") {
                int d = 0;
                size_t j = k;
                bool closed = false;
                for (; j < t.size(); j++) {
                    if (t[j].s == "[") d++;
                    else if (t[j].s == "]") { d--; if (d == 0) { j++; closed = true; break; } }
                }
                if (closed) {
                    t.erase(t.begin(), t.begin() + j);
                    changed = true;
                    continue;
                }
            }
        }
        if (fam == NP_SF_CPP && t[0].ident && t[0].s == "template") {
            if (t.size() > 1 && t[1].s == "<") {
                int ang = 0;
                size_t j = 1;
                bool closed = false;
                for (; j < t.size(); j++) {
                    if (t[j].s == "<") ang++;
                    else if (t[j].s == ">") { ang--; if (ang == 0) { j++; closed = true; break; } }
                }
                if (closed) {
                    t.erase(t.begin(), t.begin() + j);
                    changed = true;
                    continue;
                }
            } else {
                t.erase(t.begin());
                changed = true;
                continue;
            }
        }
        if ((fam == NP_SF_JAVA || fam == NP_SF_SWIFT || fam == NP_SF_RUST) &&
            !t.empty() && t[0].s == "<") {
            int ang = 0;
            size_t j = 0;
            bool closed = false;
            for (; j < t.size(); j++) {
                if (t[j].s == "<") ang++;
                else if (t[j].s == ">") { ang--; if (ang == 0) { j++; closed = true; break; } }
            }
            if (closed && j < t.size()) {
                t.erase(t.begin(), t.begin() + j);
                changed = true;
                continue;
            }
        }
    }
}

static bool np_sym_forbidden_func_name(const std::string& low) {
    static const std::unordered_set<std::string> bad = {
        "if","else","for","while","switch","catch","return","do","try","finally","case","default",
        "sizeof","alignof","decltype","typeid","noexcept","requires","static_assert","assert",
        "new","delete","throw","using","typedef","namespace","template","class","struct","union",
        "enum","interface","record","trait","impl","fn","func","function","def","fun",
        "synchronized","lock","foreach","when","with","super","this","base","typeof","nameof",
        "sizeof","operator","public","private","protected","internal","static","final","abstract",
        "virtual","inline","explicit","extern","friend","mutable","volatile","register","thread_local",
        "constexpr","consteval","constinit","override","sealed","partial","readonly","await","yield",
        "in","is","as","let","var","const","return","checked","unchecked","fixed","unsafe"
    };
    return bad.count(low) > 0;
}

static bool np_sym_lhs_name(const std::vector<NpSymTok>& t, int eq_idx, std::string& name, int& line) {
    int pd = 0, bd = 0, colon = -1;
    for (int i = 0; i < eq_idx && i < (int)t.size(); i++) {
        const std::string& s = t[i].s;
        if (s == "(") pd++;
        else if (s == ")") { if (pd > 0) pd--; }
        else if (s == "[") bd++;
        else if (s == "]") { if (bd > 0) bd--; }
        else if (s == ":" && pd == 0 && bd == 0) colon = i;
    }
    int p = (colon >= 0 ? colon - 1 : eq_idx - 1);
    if (p >= 0 && t[p].s == ">") {
        int ad = 0;
        for (; p >= 0; p--) {
            if (t[p].s == ">") ad++;
            else if (t[p].s == "<") { ad--; if (ad == 0) { p--; break; } }
        }
    }
    if (p < 0 || p >= (int)t.size() || !t[p].ident) return false;
    if (p > 0 && (t[p - 1].s == "." || t[p - 1].s == "::")) return false;
    std::string lw = np_to_lower_str(t[p].s);
    static const std::unordered_set<std::string> bad = {
        "const","let","var","static","async","public","private","protected","readonly","export",
        "default","function","class","return","new","this","super","await","yield","void","typeof",
        "delete","type","interface","declare","abstract","final","override","get","set"
    };
    if (bad.count(lw)) return false;
    name = t[p].s;
    line = t[p].line;
    return true;
}

static bool np_sym_detect_class(const std::vector<NpSymTok>& orig, NpSymFamily fam, int depth,
                                NpSymItem& item, int& scope_kind) {
    scope_kind = 0;
    std::vector<NpSymTok> t = orig;
    np_sym_preprocess(t, fam);
    if (t.empty()) return false;
    if (fam == NP_SF_CPP || fam == NP_SF_JS || fam == NP_SF_JAVA || fam == NP_SF_PHP) {
        for (size_t k = 0; k < t.size() && k < 3; k++) {
            if (t[k].ident && t[k].s == "namespace") {
                bool ok = true;
                for (size_t m = 0; m < k; m++) {
                    std::string lm = np_to_lower_str(t[m].s);
                    if (!(t[m].ident && (lm == "inline" || lm == "export" || lm == "declare"))) ok = false;
                }
                if (ok) {
                    scope_kind = 2;
                    return true;
                }
            }
        }
    }
    if (fam == NP_SF_CPP && t.size() == 1 && t[0].ident && t[0].s == "extern") {
        scope_kind = 2;
        return true;
    }
    if (fam == NP_SF_RUST) {
        if (t[0].ident && t[0].s == "mod") { scope_kind = 2; return true; }
        if (t[0].ident && t[0].s == "macro_rules") { scope_kind = 4; return true; }
        for (size_t k = 0; k < t.size() && k < 3; k++) {
            if (t[k].ident && t[k].s == "impl") {
                size_t j = k + 1;
                if (j < t.size() && t[j].s == "<") {
                    int ad = 0;
                    for (; j < t.size(); j++) {
                        if (t[j].s == "<") ad++;
                        else if (t[j].s == ">") { ad--; if (ad == 0) { j++; break; } }
                    }
                }
                size_t for_pos = t.size();
                int ad = 0;
                for (size_t q = j; q < t.size(); q++) {
                    if (t[q].s == "<") ad++;
                    else if (t[q].s == ">") { if (ad > 0) ad--; }
                    else if (ad == 0 && t[q].ident && t[q].s == "for") { for_pos = q; break; }
                }
                size_t target_start = (for_pos < t.size()) ? for_pos + 1 : j;
                for (size_t q = target_start; q < t.size(); q++) {
                    if (!t[q].ident) continue;
                    std::string lw = np_to_lower_str(t[q].s);
                    if (lw == "const" || lw == "unsafe" || lw == "dyn" || lw == "mut" ||
                        lw == "where" || lw == "for") continue;
                    item.name = t[q].s;
                    item.kind = "class";
                    item.detail = "impl";
                    item.line = t[k].line;
                    item.depth = depth;
                    break;
                }
                scope_kind = 3;
                return true;
            }
        }
    }
    int pd = 0, bd = 0;
    for (size_t i = 0; i < t.size(); i++) {
        const std::string& s = t[i].s;
        if (s == "(") { pd++; continue; }
        if (s == ")") { if (pd > 0) pd--; continue; }
        if (s == "[") { bd++; continue; }
        if (s == "]") { if (bd > 0) bd--; continue; }
        if (pd > 0 || bd > 0) continue;
        if (!t[i].ident) continue;
        std::string low = np_to_lower_str(t[i].s);
        bool is_kw = false;
        if (fam == NP_SF_CPP) is_kw = (low == "class" || low == "struct" || low == "union" || low == "enum");
        else if (fam == NP_SF_JS) is_kw = (low == "class" || low == "interface" || low == "enum");
        else if (fam == NP_SF_JAVA) is_kw = (low == "class" || low == "interface" || low == "enum" || low == "record" || low == "struct" || low == "object");
        else if (fam == NP_SF_SWIFT) is_kw = (low == "class" || low == "struct" || low == "enum" || low == "protocol" || low == "extension" || low == "actor");
        else if (fam == NP_SF_PHP) is_kw = (low == "class" || low == "interface" || low == "trait" || low == "enum");
        else if (fam == NP_SF_RUST) is_kw = (low == "struct" || low == "enum" || low == "trait" || low == "union");
        if (!is_kw) continue;
        size_t ni = i + 1;
        if (fam == NP_SF_CPP && low == "enum" && ni < t.size() && t[ni].ident) {
            std::string lw2 = np_to_lower_str(t[ni].s);
            if (lw2 == "class" || lw2 == "struct") ni++;
        }
        if (fam == NP_SF_JAVA && low == "record" && ni < t.size() && t[ni].ident) {
            std::string lw2 = np_to_lower_str(t[ni].s);
            if (lw2 == "class" || lw2 == "struct") ni++;
        }
        if (ni >= t.size() || !t[ni].ident) continue;
        std::string name = t[ni].s;
        std::string low_name = np_to_lower_str(name);
        if (low_name == "class" || low_name == "struct" || low_name == "interface" ||
            low_name == "enum" || low_name == "extends" || low_name == "implements") continue;
        bool ok = true;
        if (ni + 1 < t.size()) {
            const std::string& nx = t[ni + 1].s;
            std::string lnx = t[ni + 1].ident ? np_to_lower_str(nx) : nx;
            if (fam == NP_SF_CPP) {
                if (!(nx == ":" || (t[ni + 1].ident && lnx == "final"))) ok = false;
            } else if (fam == NP_SF_JS) {
                if (!(nx == "<" || (t[ni + 1].ident && (lnx == "extends" || lnx == "implements")))) ok = false;
            } else if (fam == NP_SF_JAVA) {
                if (!(nx == "<" || nx == "(" || nx == ":" || nx == "[" ||
                      (t[ni + 1].ident && (lnx == "extends" || lnx == "implements" || lnx == "permits" ||
                       lnx == "where" || lnx == "by" || lnx == "private" || lnx == "public" ||
                       lnx == "protected" || lnx == "internal" || lnx == "constructor" ||
                       lnx == "final" || lnx == "open" || lnx == "data" || lnx == "sealed" ||
                       lnx == "static" || lnx == "abstract")))) ok = false;
            } else if (fam == NP_SF_SWIFT) {
                if (!(nx == "<" || nx == ":" || nx == "." || (t[ni + 1].ident && lnx == "where"))) ok = false;
            } else if (fam == NP_SF_PHP) {
                if (!(nx == ":" || (t[ni + 1].ident && (lnx == "extends" || lnx == "implements")))) ok = false;
            } else if (fam == NP_SF_RUST) {
                if (!(nx == "<" || nx == ":" || (t[ni + 1].ident && lnx == "where"))) ok = false;
            }
        }
        if (!ok) continue;
        item.name = name;
        item.kind = "class";
        item.detail = low;
        item.line = t[ni].line;
        item.depth = depth;
        scope_kind = 1;
        return true;
    }
    return false;
}

static bool np_sym_detect_operator(const std::vector<NpSymTok>& orig, NpSymFamily fam, int depth, NpSymItem& item) {
    if (fam != NP_SF_CPP && fam != NP_SF_JAVA) return false;
    std::vector<NpSymTok> t = orig;
    np_sym_preprocess(t, fam);
    int oi = -1;
    for (size_t i = 0; i < t.size(); i++) {
        if (t[i].ident && t[i].s == "operator") { oi = (int)i; break; }
    }
    if (oi < 0) return false;
    int j = oi + 1;
    std::string sp;
    if (j + 1 < (int)t.size() && t[j].s == "(" && t[j + 1].s == ")") {
        sp = "()";
        j += 2;
    } else if (j + 1 < (int)t.size() && t[j].s == "[" && t[j + 1].s == "]") {
        sp = "[]";
        j += 2;
    } else {
        while (j < (int)t.size() && t[j].s != "(") {
            sp += t[j].s;
            j++;
            if (sp.size() > 24) break;
        }
    }
    if (sp.empty()) return false;
    if (j >= (int)t.size() || t[j].s != "(") return false;
    int d = 0, close = -1;
    for (int k = j; k < (int)t.size(); k++) {
        if (t[k].s == "(") d++;
        else if (t[k].s == ")") { d--; if (d == 0) { close = k; break; } }
    }
    if (close < 0) return false;
    if (!sp.empty() && (std::isalpha((unsigned char)sp[0]) || sp[0] == '_')) sp = " " + sp;
    std::string prefix;
    int p = oi - 1;
    while (p - 1 >= 0 && t[p].s == "::" && t[p - 1].ident) {
        prefix = t[p - 1].s + "::" + prefix;
        p -= 2;
    }
    item.name = prefix + "operator" + sp;
    item.kind = "function";
    item.detail = "func";
    item.line = t[oi].line;
    item.depth = depth;
    return true;
}

static bool np_sym_detect_js_function(const std::vector<NpSymTok>& orig, int depth, NpSymItem& item) {
    std::vector<NpSymTok> t = orig;
    np_sym_preprocess(t, NP_SF_JS);
    if (t.empty()) return false;
    int pd = 0, bd = 0, fi = -1;
    for (int i = 0; i < (int)t.size(); i++) {
        const std::string& s = t[i].s;
        if (s == "(") pd++;
        else if (s == ")") { if (pd > 0) pd--; }
        else if (s == "[") bd++;
        else if (s == "]") { if (bd > 0) bd--; }
        if (pd == 0 && bd == 0 && t[i].ident && t[i].s == "function") { fi = i; break; }
    }
    if (fi < 0) return false;
    int j = fi + 1;
    if (j < (int)t.size() && t[j].s == "*") j++;
    std::string name;
    int line = 0;
    if (j < (int)t.size() && t[j].ident) {
        name = t[j].s;
        line = t[j].line;
        int k = j + 1;
        if (k >= (int)t.size() || (t[k].s != "(" && t[k].s != "<")) return false;
    } else if (j < (int)t.size() && t[j].s == "(") {
        int eq = -1;
        pd = 0; bd = 0;
        for (int i = 0; i < fi; i++) {
            const std::string& s = t[i].s;
            if (s == "(") pd++;
            else if (s == ")") { if (pd > 0) pd--; }
            else if (s == "[") bd++;
            else if (s == "]") { if (bd > 0) bd--; }
            else if (pd == 0 && bd == 0 && s == "=") eq = i;
        }
        if (eq < 0) return false;
        if (!np_sym_lhs_name(t, eq, name, line)) return false;
    } else {
        return false;
    }
    if (np_sym_forbidden_func_name(np_to_lower_str(name))) return false;
    item.name = name;
    item.kind = "function";
    item.detail = "func";
    item.line = line;
    item.depth = depth;
    return true;
}

static bool np_sym_detect_js_arrow(const std::vector<NpSymTok>& orig, int depth, NpSymItem& item, bool block_header) {
    std::vector<NpSymTok> t = orig;
    np_sym_preprocess(t, NP_SF_JS);
    if (t.empty()) return false;
    int pd = 0, bd = 0, arrow = -1;
    for (int i = 0; i < (int)t.size(); i++) {
        const std::string& s = t[i].s;
        if (s == "(") pd++;
        else if (s == ")") { if (pd > 0) pd--; }
        else if (s == "[") bd++;
        else if (s == "]") { if (bd > 0) bd--; }
        if (pd == 0 && bd == 0 && s == "=>") arrow = i;
    }
    if (arrow < 0) return false;
    if (block_header && arrow != (int)t.size() - 1) return false;
    pd = 0; bd = 0;
    int eq = -1;
    for (int i = 0; i < arrow; i++) {
        const std::string& s = t[i].s;
        if (s == "(") pd++;
        else if (s == ")") { if (pd > 0) pd--; }
        else if (s == "[") bd++;
        else if (s == "]") { if (bd > 0) bd--; }
        if (pd == 0 && bd == 0 && s == "=") eq = i;
    }
    if (eq < 0) return false;
    std::string name;
    int line = 0;
    if (!np_sym_lhs_name(t, eq, name, line)) return false;
    if (np_sym_forbidden_func_name(np_to_lower_str(name))) return false;
    item.name = name;
    item.kind = "function";
    item.detail = "func";
    item.line = line;
    item.depth = depth;
    return true;
}

static bool np_sym_detect_rust_fn(const std::vector<NpSymTok>& orig, int depth, NpSymItem& item) {
    std::vector<NpSymTok> t = orig;
    np_sym_preprocess(t, NP_SF_RUST);
    if (t.empty()) return false;
    int pd = 0, bd = 0;
    for (int i = 0; i < (int)t.size(); i++) {
        const std::string& s = t[i].s;
        if (s == "(") pd++;
        else if (s == ")") { if (pd > 0) pd--; }
        else if (s == "[") bd++;
        else if (s == "]") { if (bd > 0) bd--; }
        if (pd == 0 && bd == 0 && t[i].ident && t[i].s == "fn") {
            if (i + 1 >= (int)t.size() || !t[i + 1].ident) return false;
            bool has_paren = false;
            for (int j = i + 2; j < (int)t.size(); j++) {
                if (t[j].s == "(") { has_paren = true; break; }
            }
            if (!has_paren) return false;
            item.name = t[i + 1].s;
            item.kind = "function";
            item.detail = "func";
            item.line = t[i + 1].line;
            item.depth = depth;
            return true;
        }
    }
    return false;
}

static bool np_sym_detect_generic_function(const std::vector<NpSymTok>& orig, NpSymFamily fam, int depth, NpSymItem& item) {
    std::vector<NpSymTok> t = orig;
    np_sym_preprocess(t, fam);
    if (t.empty()) return false;
    int open_idx = -1;
    int bd = 0;
    for (int i = 0; i < (int)t.size(); i++) {
        const std::string& s = t[i].s;
        if (s == "[") { bd++; continue; }
        if (s == "]") { if (bd > 0) bd--; continue; }
        if (s != "(" || bd != 0) continue;
        if (i > 0 && t[i - 1].ident) {
            std::string lp = np_to_lower_str(t[i - 1].s);
            if (lp == "decltype" || lp == "noexcept" || lp == "alignof" || lp == "alignas" ||
                lp == "sizeof" || lp == "typeof" || lp == "__attribute__" || lp == "__declspec" ||
                lp == "nameof" || lp == "checked" || lp == "unchecked" || lp == "requires" ||
                lp == "assert" || lp == "static_assert") {
                int d = 0;
                int j = i;
                for (; j < (int)t.size(); j++) {
                    if (t[j].s == "(") d++;
                    else if (t[j].s == ")") { d--; if (d == 0) break; }
                }
                i = j;
                continue;
            }
        }
        open_idx = i;
        break;
    }
    if (open_idx < 0) return false;
    for (int i = 0; i < open_idx; i++) {
        if (t[i].s == "=") return false;
    }
    int name_idx = -1;
    std::string name;
    int prev = open_idx - 1;
    if (prev >= 0 && t[prev].ident) {
        name_idx = prev;
        name = t[prev].s;
        if (name_idx - 1 >= 0 && t[name_idx - 1].s == "#") {
            name = "#" + name;
            name_idx--;
        }
        if (name_idx - 1 >= 0 && t[name_idx - 1].s == "~") {
            name = "~" + name;
            name_idx--;
        }
        if (fam == NP_SF_CPP) {
            int j = name_idx - 1;
            while (j - 1 >= 0 && t[j].s == "::" && t[j - 1].ident) {
                name = t[j - 1].s + "::" + name;
                name_idx = j - 1;
                j = name_idx - 1;
            }
        }
    } else if (prev >= 0 && t[prev].s == ">") {
        int ad = 0;
        int j = prev;
        for (; j >= 0; j--) {
            if (t[j].s == ">") ad++;
            else if (t[j].s == "<") { ad--; if (ad == 0) break; }
        }
        if (j > 0 && t[j - 1].ident) {
            name_idx = j - 1;
            name = t[name_idx].s;
        }
    }
    if (name.empty()) return false;
    int d = 0, close = -1;
    for (int i = open_idx; i < (int)t.size(); i++) {
        if (t[i].s == "(") d++;
        else if (t[i].s == ")") { d--; if (d == 0) { close = i; break; } }
    }
    if (close < 0) return false;
    std::string base = name;
    size_t q = base.rfind("::");
    if (q != std::string::npos) base = base.substr(q + 2);
    if (!base.empty() && (base[0] == '~' || base[0] == '#')) base.erase(0, 1);
    if (np_sym_forbidden_func_name(np_to_lower_str(base))) return false;
    item.name = name;
    item.kind = "function";
    item.detail = "func";
    item.line = t[name_idx >= 0 ? name_idx : prev].line;
    item.depth = depth;
    return true;
}

static void np_sym_scan_tokens(const std::string& src, NpSymFamily fam, std::vector<NpSymItem>& out) {
    std::vector<NpSymTok> toks = np_sym_lex(src, fam);
    std::vector<int> scopes;
    scopes.push_back(0);
    int class_depth = 0;
    std::vector<NpSymTok> stmt;
    for (size_t ti = 0; ti < toks.size(); ti++) {
        const NpSymTok& tok = toks[ti];
        if (tok.s == "{") {
            bool allow = (scopes.back() == 0 || scopes.back() == 1 || scopes.back() == 2);
            int next_scope = 4;
            if (allow) {
                int scope_kind = 0;
                NpSymItem item;
                bool class_done = np_sym_detect_class(stmt, fam, class_depth, item, scope_kind);
                if (class_done) {
                    if (scope_kind == 1) {
                        out.push_back(item);
                        next_scope = 2;
                    } else if (scope_kind == 2) {
                        next_scope = 1;
                    } else if (scope_kind == 3) {
                        if (!item.name.empty()) out.push_back(item);
                        next_scope = 2;
                    } else {
                        next_scope = 4;
                    }
                } else {
                    bool fn = false;
                    if (fam == NP_SF_RUST) fn = np_sym_detect_rust_fn(stmt, class_depth, item);
                    else if (np_sym_detect_operator(stmt, fam, class_depth, item)) fn = true;
                    else if (fam == NP_SF_JS) {
                        if (np_sym_detect_js_arrow(stmt, class_depth, item, true)) fn = true;
                        else if (np_sym_detect_js_function(stmt, class_depth, item)) fn = true;
                        else fn = np_sym_detect_generic_function(stmt, fam, class_depth, item);
                    } else {
                        fn = np_sym_detect_generic_function(stmt, fam, class_depth, item);
                    }
                    if (fn) {
                        out.push_back(item);
                        next_scope = 3;
                    }
                }
            }
            scopes.push_back(next_scope);
            if (next_scope == 2) class_depth++;
            stmt.clear();
        } else if (tok.s == "}") {
            stmt.clear();
            if (scopes.size() > 1) {
                int sc = scopes.back();
                scopes.pop_back();
                if (sc == 2 && class_depth > 0) class_depth--;
            }
        } else if (tok.s == ";") {
            if (fam == NP_SF_JS && (scopes.back() == 0 || scopes.back() == 1 || scopes.back() == 2)) {
                NpSymItem item;
                if (np_sym_detect_js_arrow(stmt, class_depth, item, false)) out.push_back(item);
            }
            stmt.clear();
        } else {
            stmt.push_back(tok);
        }
    }
}

static void np_sym_scan_python(const std::string& src, std::vector<NpSymItem>& out) {
    std::vector<std::string> lines = np_sym_split_lines(src);
    struct PyScope { int indent; bool cls; };
    std::vector<PyScope> stack;
    std::string triple;
    for (size_t li = 0; li < lines.size(); li++) {
        const std::string& raw = lines[li];
        std::string code;
        code.reserve(raw.size());
        for (size_t i = 0; i < raw.size();) {
            char c = raw[i];
            if (!triple.empty()) {
                if (i + 3 <= raw.size() && raw.compare(i, 3, triple) == 0) {
                    triple.clear();
                    i += 3;
                } else {
                    i++;
                }
                continue;
            }
            if (c == '#') break;
            if (c == '"' || c == '\'') {
                std::string q3(3, c);
                if (i + 3 <= raw.size() && raw.compare(i, 3, q3) == 0) {
                    size_t close = raw.find(q3, i + 3);
                    if (close == std::string::npos) {
                        triple = q3;
                        i = raw.size();
                    } else {
                        i = close + 3;
                    }
                    continue;
                }
                char q = c;
                i++;
                while (i < raw.size()) {
                    if (raw[i] == '\\') { i += 2; continue; }
                    if (raw[i] == q) { i++; break; }
                    i++;
                }
                continue;
            }
            code.push_back(c);
            i++;
        }
        size_t start = 0;
        int indent = 0;
        while (start < code.size() && (code[start] == ' ' || code[start] == '\t')) {
            if (code[start] == '\t') indent += 4; else indent++;
            start++;
        }
        bool has_code = false;
        for (size_t k = start; k < code.size(); k++) {
            if (code[k] != ' ' && code[k] != '\t') { has_code = true; break; }
        }
        if (!has_code) continue;
        while (!stack.empty() && indent <= stack.back().indent) stack.pop_back();
        std::string trimmed = code.substr(start);
        while (!trimmed.empty() && (trimmed.back() == ' ' || trimmed.back() == '\t')) trimmed.pop_back();
        std::string kind, name, detail;
        size_t p = 0;
        if (trimmed.compare(0, 5, "class") == 0 && trimmed.size() > 5 &&
            (trimmed[5] == ' ' || trimmed[5] == '\t')) {
            p = 5;
            while (p < trimmed.size() && (trimmed[p] == ' ' || trimmed[p] == '\t')) p++;
            size_t ns = p;
            while (p < trimmed.size() && (np_sym_ident_char((unsigned char)trimmed[p]) || (unsigned char)trimmed[p] >= 0x80)) p++;
            if (p > ns) {
                name = trimmed.substr(ns, p - ns);
                kind = "class";
                detail = "class";
            }
        } else {
            if (trimmed.compare(0, 5, "async") == 0 && trimmed.size() > 5 &&
                (trimmed[5] == ' ' || trimmed[5] == '\t')) {
                p = 5;
                while (p < trimmed.size() && (trimmed[p] == ' ' || trimmed[p] == '\t')) p++;
            }
            if (trimmed.compare(p, 3, "def") == 0 && p + 3 < trimmed.size() &&
                (trimmed[p + 3] == ' ' || trimmed[p + 3] == '\t')) {
                p += 3;
                while (p < trimmed.size() && (trimmed[p] == ' ' || trimmed[p] == '\t')) p++;
                size_t ns = p;
                while (p < trimmed.size() && (np_sym_ident_char((unsigned char)trimmed[p]) || (unsigned char)trimmed[p] >= 0x80)) p++;
                if (p > ns) {
                    name = trimmed.substr(ns, p - ns);
                    kind = "function";
                    detail = "func";
                }
            }
        }
        if (!kind.empty()) {
            int depth = (int)stack.size();
            out.push_back({name, kind, detail, (int)li + 1, depth});
            stack.push_back({indent, kind == "class"});
        }
    }
}

static void np_sym_scan_go(const std::string& src, std::vector<NpSymItem>& out) {
    std::vector<NpSymTok> toks = np_sym_lex(src, NP_SF_GO);
    int brace = 0;
    for (size_t i = 0; i < toks.size(); i++) {
        const NpSymTok& tok = toks[i];
        if (tok.s == "{") { brace++; continue; }
        if (tok.s == "}") { if (brace > 0) brace--; continue; }
        if (brace != 0 || !tok.ident) continue;
        if (tok.s == "type") {
            size_t j = i + 1;
            if (j >= toks.size() || !toks[j].ident) continue;
            std::string name = toks[j].s;
            int line = toks[j].line;
            j++;
            if (j < toks.size() && toks[j].ident && (toks[j].s == "struct" || toks[j].s == "interface")) {
                out.push_back({name, "class", toks[j].s, line, 0});
            }
        } else if (tok.s == "func") {
            size_t j = i + 1;
            std::string recv;
            if (j < toks.size() && toks[j].s == "(") {
                int d = 0;
                size_t k = j;
                std::vector<NpSymTok> inner;
                bool star = false;
                int bd = 0;
                for (; k < toks.size(); k++) {
                    if (toks[k].s == "(") { d++; if (d == 1) continue; }
                    else if (toks[k].s == ")") { d--; if (d == 0) break; }
                    if (d == 1) {
                        if (toks[k].s == "[") { bd++; continue; }
                        if (toks[k].s == "]") { if (bd > 0) bd--; continue; }
                        if (bd == 0) inner.push_back(toks[k]);
                    }
                }
                if (k >= toks.size()) continue;
                j = k + 1;
                std::vector<std::string> idents;
                bool seen_star = false;
                for (const auto& it : inner) {
                    if (it.s == "*") { seen_star = true; continue; }
                    if (it.ident) {
                        if (!seen_star && it.s == "mut") continue;
                        idents.push_back(it.s);
                    }
                }
                if (seen_star) {
                    for (size_t q = 0; q < inner.size(); q++) {
                        if (inner[q].s == "*") {
                            for (size_t w = q + 1; w < inner.size(); w++) {
                                if (inner[w].ident) { recv = inner[w].s; break; }
                            }
                            break;
                        }
                    }
                    (void)star;
                } else if (idents.size() >= 2) {
                    recv = idents[1];
                } else if (idents.size() == 1) {
                    recv = idents[0];
                }
            }
            if (j >= toks.size() || !toks[j].ident) continue;
            std::string name = toks[j].s;
            int line = toks[j].line;
            if (!recv.empty()) name = recv + "." + name;
            out.push_back({name, "function", "func", line, 0});
            i = j;
        }
    }
}

static std::string np_sym_ruby_clean(const std::string& line) {
    std::string out;
    char q = 0;
    for (size_t i = 0; i < line.size(); i++) {
        char c = line[i];
        if (q) {
            if (c == '\\') { i++; continue; }
            if (c == q) q = 0;
            continue;
        }
        if (c == '"' || c == '\'') { q = c; continue; }
        if (c == '#') break;
        out.push_back(c);
    }
    return out;
}

static void np_sym_scan_ruby(const std::string& src, std::vector<NpSymItem>& out) {
    std::vector<std::string> lines = np_sym_split_lines(src);
    struct RbBlock { int kind; };
    std::vector<RbBlock> blocks;
    for (size_t li = 0; li < lines.size(); li++) {
        std::string t = np_sym_ruby_clean(lines[li]);
        size_t a = t.find_first_not_of(" \t");
        if (a == std::string::npos) continue;
        size_t b = t.find_last_not_of(" \t");
        t = t.substr(a, b - a + 1);
        if (t.empty()) continue;
        auto is_word = [&](const std::string& w) -> bool {
            if (t.compare(0, w.size(), w) != 0) return false;
            return t.size() == w.size() || t[w.size()] == ' ' || t[w.size()] == '\t' || t[w.size()] == ';';
        };
        if (is_word("end")) {
            if (!blocks.empty()) blocks.pop_back();
            continue;
        }
        int depth = 0;
        for (const auto& bl : blocks) if (bl.kind == 1) depth++;
        if (is_word("class") || is_word("module")) {
            bool is_class = is_word("class");
            size_t p = is_class ? 5 : 6;
            while (p < t.size() && (t[p] == ' ' || t[p] == '\t')) p++;
            size_t ns = p;
            while (p < t.size() && (np_sym_ident_char((unsigned char)t[p]) || t[p] == ':' || (unsigned char)t[p] >= 0x80)) p++;
            if (p > ns) {
                std::string name = t.substr(ns, p - ns);
                out.push_back({name, "class", is_class ? "class" : "module", (int)li + 1, depth});
                blocks.push_back({1});
            } else {
                blocks.push_back({0});
            }
            continue;
        }
        if (is_word("def")) {
            size_t p = 3;
            while (p < t.size() && (t[p] == ' ' || t[p] == '\t')) p++;
            size_t ns = p;
            while (p < t.size() && t[p] != ' ' && t[p] != '\t' && t[p] != '(' && t[p] != ';') p++;
            if (p > ns) {
                std::string name = t.substr(ns, p - ns);
                out.push_back({name, "function", "func", (int)li + 1, depth});
                blocks.push_back({1});
            } else {
                blocks.push_back({0});
            }
            continue;
        }
        bool opener = is_word("if") || is_word("unless") || is_word("while") || is_word("until") ||
                      is_word("for") || is_word("case") || is_word("begin");
        if (!opener && t.size() >= 3 && t.compare(t.size() - 2, 2, "do") == 0 &&
            (t[t.size() - 3] == ' ' || t[t.size() - 3] == '\t')) opener = true;
        if (opener) blocks.push_back({0});
    }
}

static void np_sym_scan_lua(const std::string& src, std::vector<NpSymItem>& out) {
    std::vector<std::string> lines = np_sym_split_lines(src);
    for (size_t li = 0; li < lines.size(); li++) {
        std::string line = lines[li];
        size_t cm = line.find("--");
        if (cm != std::string::npos) line = line.substr(0, cm);
        size_t a = line.find_first_not_of(" \t");
        if (a == std::string::npos) continue;
        std::string t = line.substr(a);
        if (t.compare(0, 9, "local function ") == 0) t = t.substr(15);
        else if (t.compare(0, 9, "function ") == 0) t = t.substr(9);
        else continue;
        size_t p = 0;
        while (p < t.size() && (t[p] == ' ' || t[p] == '\t')) p++;
        size_t ns = p;
        while (p < t.size() && t[p] != '(' && t[p] != ' ' && t[p] != '\t') p++;
        if (p > ns) {
            out.push_back({t.substr(ns, p - ns), "function", "func", (int)li + 1, 0});
        }
    }
}

static void np_sym_scan_shell(const std::string& src, std::vector<NpSymItem>& out, bool powershell) {
    std::vector<std::string> lines = np_sym_split_lines(src);
    for (size_t li = 0; li < lines.size(); li++) {
        std::string line = lines[li];
        size_t a = line.find_first_not_of(" \t");
        if (a == std::string::npos || line[a] == '#') continue;
        std::string t = line.substr(a);
        std::string name;
        if (powershell) {
            std::string low = np_to_lower_str(t);
            size_t kwlen = 0;
            if (low.compare(0, 9, "function ") == 0) kwlen = 9;
            else if (low.compare(0, 7, "filter ") == 0) kwlen = 7;
            if (kwlen == 0) continue;
            size_t p = kwlen;
            while (p < t.size() && (t[p] == ' ' || t[p] == '\t')) p++;
            size_t ns = p;
            while (p < t.size() && (np_sym_ident_char((unsigned char)t[p]) || t[p] == '-' || t[p] == ':')) p++;
            if (p > ns) name = t.substr(ns, p - ns);
        } else {
            std::string s = t;
            if (s.compare(0, 9, "function ") == 0) {
                size_t p = 9;
                while (p < s.size() && (s[p] == ' ' || s[p] == '\t')) p++;
                size_t ns = p;
                while (p < s.size() && (np_sym_ident_char((unsigned char)s[p]) || s[p] == '-')) p++;
                if (p > ns) name = s.substr(ns, p - ns);
            } else {
                size_t p = 0;
                if (p < s.size() && np_sym_ident_start((unsigned char)s[p])) {
                    size_t ns = p;
                    while (p < s.size() && (np_sym_ident_char((unsigned char)s[p]) || s[p] == '-')) p++;
                    size_t q = p;
                    while (q < s.size() && (s[q] == ' ' || s[q] == '\t')) q++;
                    if (q + 1 < s.size() && s[q] == '(' && s[q + 1] == ')') {
                        name = s.substr(ns, p - ns);
                    }
                }
            }
        }
        if (!name.empty()) out.push_back({name, "function", "func", (int)li + 1, 0});
    }
}

EXPORT char* np_scan_symbols(const char* text, const char* filename, const char* forced_lang, int* out_count) {
    if (out_count) *out_count = 0;
    if (!text) return nullptr;
    std::string src(text);
    if (src.size() >= 3 && (unsigned char)src[0] == 0xEF && (unsigned char)src[1] == 0xBB && (unsigned char)src[2] == 0xBF) {
        src.erase(0, 3);
    }
    std::string fn = filename ? filename : "";
    std::string fl = forced_lang ? forced_lang : "";
    std::string lfl = np_to_lower_str(fl);
    if (lfl == "auto" || lfl == "auto (by file extension)" || lfl == "text_only") fl.clear();
    NpLangId lang = np_detect_lang(fn, fl);
    NpSymFamily fam = np_sym_family(lang);
    std::vector<NpSymItem> syms;
    if (lang == NP_LANG_PYTHON) np_sym_scan_python(src, syms);
    else if (lang == NP_LANG_GO) np_sym_scan_go(src, syms);
    else if (lang == NP_LANG_RUBY) np_sym_scan_ruby(src, syms);
    else if (lang == NP_LANG_LUA) np_sym_scan_lua(src, syms);
    else if (lang == NP_LANG_SHELL) np_sym_scan_shell(src, syms, false);
    else if (lang == NP_LANG_BATCH) np_sym_scan_shell(src, syms, true);
    else if (fam != NP_SF_NONE) np_sym_scan_tokens(src, fam, syms);
    std::string json = "[";
    for (size_t i = 0; i < syms.size(); i++) {
        if (i) json += ",";
        json += "{\"name\":\"" + np_json_escape(syms[i].name) + "\",";
        json += "\"kind\":\"" + np_json_escape(syms[i].kind) + "\",";
        json += "\"detail\":\"" + np_json_escape(syms[i].detail) + "\",";
        json += "\"line\":" + std::to_string(syms[i].line) + ",";
        json += "\"depth\":" + std::to_string(syms[i].depth) + "}";
    }
    json += "]";
    if (out_count) *out_count = (int)syms.size();
    return dup_string(json, nullptr);
}

static std::wstring np_utf8_to_wide(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    if (n <= 0) return L"";
    std::wstring out((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), &out[0], n);
    return out;
}
static std::string np_wide_to_utf8(const std::wstring& w) {
    if (w.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return "";
    std::string out((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), &out[0], n, nullptr, nullptr);
    return out;
}

static std::string np_utf16_to_utf8(const std::string& raw, bool little_endian) {
    std::string out;
    size_t i = 2;
    while (i + 1 < raw.size()) {
        uint16_t u = little_endian
            ? (uint16_t)((unsigned char)raw[i] | ((unsigned char)raw[i + 1] << 8))
            : (uint16_t)(((unsigned char)raw[i] << 8) | (unsigned char)raw[i + 1]);
        i += 2;
        uint32_t cp = u;
        if (u >= 0xD800 && u <= 0xDBFF && i + 1 < raw.size()) {
            uint16_t lo = little_endian
                ? (uint16_t)((unsigned char)raw[i] | ((unsigned char)raw[i + 1] << 8))
                : (uint16_t)(((unsigned char)raw[i] << 8) | (unsigned char)raw[i + 1]);
            if (lo >= 0xDC00 && lo <= 0xDFFF) {
                cp = 0x10000 + ((u - 0xD800) << 10) + (lo - 0xDC00);
                i += 2;
            }
        }
        if (cp < 0x80) out += (char)cp;
        else if (cp < 0x800) {
            out += (char)(0xC0 | (cp >> 6));
            out += (char)(0x80 | (cp & 0x3F));
        } else if (cp < 0x10000) {
            out += (char)(0xE0 | (cp >> 12));
            out += (char)(0x80 | ((cp >> 6) & 0x3F));
            out += (char)(0x80 | (cp & 0x3F));
        } else {
            out += (char)(0xF0 | (cp >> 18));
            out += (char)(0x80 | ((cp >> 12) & 0x3F));
            out += (char)(0x80 | ((cp >> 6) & 0x3F));
            out += (char)(0x80 | (cp & 0x3F));
        }
    }
    return out;
}

static bool np_read_text_file_utf8(const std::filesystem::path& p, std::string& out, size_t max_bytes) {
    std::error_code ec;
    auto sz = std::filesystem::file_size(p, ec);
    if (ec || sz > max_bytes) return false;
    std::ifstream in(p, std::ios::binary);
    if (!in) return false;
    std::string raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (raw.size() >= 2 && (unsigned char)raw[0] == 0xFF && (unsigned char)raw[1] == 0xFE) {
        out = np_utf16_to_utf8(raw, true);
        return true;
    }
    if (raw.size() >= 2 && (unsigned char)raw[0] == 0xFE && (unsigned char)raw[1] == 0xFF) {
        out = np_utf16_to_utf8(raw, false);
        return true;
    }
    if (raw.size() >= 3 && (unsigned char)raw[0] == 0xEF && (unsigned char)raw[1] == 0xBB && (unsigned char)raw[2] == 0xBF)
        raw.erase(0, 3);
    size_t check = std::min<size_t>(raw.size(), 8192);
    for (size_t i = 0; i < check; i++) if (raw[i] == '\0') return false;
    out.swap(raw);
    return true;
}

static bool np_ext_allowed(const std::string& filename, const std::vector<std::string>& exts) {
    if (exts.empty()) return true;
    size_t dot = filename.find_last_of('.');
    if (dot == std::string::npos) return false;
    std::string e = np_to_lower_str(filename.substr(dot));
    for (const auto& x : exts) if (e == x) return true;
    return false;
}

EXPORT char* np_find_in_files(const char* root_dir, const char* pattern,
                              int use_regex, int match_case,
                              const char* include_exts, int recursive, int max_results,
                              int* out_files_scanned, int* out_files_matched, int* out_truncated,
                              int* out_len) {
    if (out_files_scanned) *out_files_scanned = 0;
    if (out_files_matched) *out_files_matched = 0;
    if (out_truncated) *out_truncated = 0;
    if (out_len) *out_len = 0;
    if (!root_dir || !*root_dir || !pattern || !*pattern) return nullptr;
    namespace fs = std::filesystem;
    std::string root_str(root_dir);
    fs::path root(np_utf8_to_wide(root_str));
    std::regex re;
    if (use_regex && !np_compile_regex(pattern, match_case != 0, re)) return nullptr;

    std::vector<std::string> exts;
    if (include_exts && *include_exts) {
        std::string list(include_exts);
        size_t pos = 0;
        while (pos <= list.size()) {
            size_t e = list.find_first_of(";,", pos);
            if (e == std::string::npos) e = list.size();
            std::string item = list.substr(pos, e - pos);
            size_t a = item.find_first_not_of(" \t");
            size_t b = item.find_last_not_of(" \t");
            if (a != std::string::npos) item = item.substr(a, b - a + 1); else item.clear();
            if (!item.empty() && item != "*" && item != "*.*") {
                if (item[0] == '*') item.erase(0, 1);
                if (!item.empty() && item[0] != '.') item = "." + item;
                if (!item.empty()) exts.push_back(np_to_lower_str(item));
            }
            if (e >= list.size()) break;
            pos = e + 1;
        }
    }

    std::vector<fs::path> files;
    std::error_code ec;
    bool is_file = fs::is_regular_file(root, ec);
    if (is_file) {
        files.push_back(root);
    } else {
        const std::unordered_set<std::string> skip_dirs = {
            "node_modules", "__pycache__", "venv", ".venv", "build", "dist", ".idea", ".vscode", ".vs"
        };
        if (recursive) {
            fs::recursive_directory_iterator it(root, fs::directory_options::skip_permission_denied, ec);
            fs::recursive_directory_iterator end;
            for (; it != end; it.increment(ec)) {
                if (ec) { ec.clear(); it.disable_recursion_pending(); continue; }
                const fs::directory_entry& de = *it;
                std::error_code e2;
                std::string name = np_wide_to_utf8(de.path().filename().wstring());
                if (de.is_directory(e2)) {
                    std::string lname = np_to_lower_str(name);
                    if (skip_dirs.count(lname) || (!name.empty() && name[0] == '.'))
                        it.disable_recursion_pending();
                    continue;
                }
                if (!de.is_regular_file(e2)) continue;
                if (!np_ext_allowed(name, exts)) continue;
                files.push_back(de.path());
            }
        } else {
            fs::directory_iterator it(root, fs::directory_options::skip_permission_denied, ec);
            fs::directory_iterator end;
            for (; it != end; it.increment(ec)) {
                if (ec) { ec.clear(); continue; }
                const fs::directory_entry& de = *it;
                std::error_code e2;
                if (!de.is_regular_file(e2)) continue;
                std::string name = np_wide_to_utf8(de.path().filename().wstring());
                if (!np_ext_allowed(name, exts)) continue;
                files.push_back(de.path());
            }
        }
    }
    std::sort(files.begin(), files.end());

    int max_r = max_results > 0 ? max_results : 10000;
    int scanned = 0, matched_files = 0, truncated = 0, total = 0;
    std::string json = "{\"matches\":[";
    bool first_match = true;
    std::vector<std::pair<size_t, size_t>> local;
    for (const auto& f : files) {
        if (total >= max_r) { truncated = 1; break; }
        std::string content;
        if (!np_read_text_file_utf8(f, content, 64ULL * 1024ULL * 1024ULL)) continue;
        scanned++;
        local.clear();
        if (use_regex) {
            try { np_regex_matches_re(content.data(), content.size(), re, local); } catch (...) { continue; }
        } else {
            local = np_literal_matches(content, pattern, match_case != 0);
        }
        if (local.empty()) continue;
        matched_files++;
        std::string path_utf8 = np_wide_to_utf8(f.wstring());
        std::string path_json = np_json_escape(path_utf8);
        int line_no = 1;
        size_t line_start = 0, scan_pos = 0;
        for (const auto& m : local) {
            if (total >= max_r) { truncated = 1; break; }
            for (size_t k = scan_pos; k < m.first; k++) {
                if (content[k] == '\n') { line_no++; line_start = k + 1; }
            }
            scan_pos = m.first;
            int col = 1;
            for (size_t k = line_start; k < m.first; k++)
                if (((unsigned char)content[k] & 0xC0) != 0x80) col++;
            int mlen = 0;
            for (size_t k = m.first; k < m.second; k++)
                if (((unsigned char)content[k] & 0xC0) != 0x80) mlen++;
            size_t le = content.find('\n', line_start);
            if (le == std::string::npos) le = content.size();
            std::string ltext = content.substr(line_start, le - line_start);
            if (!ltext.empty() && ltext.back() == '\r') ltext.pop_back();
            if (ltext.size() > 300) ltext = ltext.substr(0, 300) + "...";
            if (!first_match) json += ",";
            first_match = false;
            json += "{\"path\":\"" + path_json + "\",\"line\":" + std::to_string(line_no) +
                    ",\"col\":" + std::to_string(col) + ",\"len\":" + std::to_string(mlen) +
                    ",\"text\":\"" + np_json_escape(ltext) + "\"}";
            total++;
        }
        if (truncated) break;
    }
    json += "],\"total\":" + std::to_string(total) + "}";
    if (out_files_scanned) *out_files_scanned = scanned;
    if (out_files_matched) *out_files_matched = matched_files;
    if (out_truncated) *out_truncated = truncated;
    return dup_string(json, out_len);
}

static std::string np_folder_lower(std::string s) {
    for (char& c : s) c = (char)std::tolower((unsigned char)c);
    return s;
}

static fs::path np_folder_from_utf8(const std::string& s) {
    return fs::path(np_utf8_to_wide(s));
}

static std::string np_folder_to_utf8(const fs::path& p) {
    return np_wide_to_utf8(p.wstring());
}

static std::unordered_set<std::string> np_folder_parse_hidden(const char* hidden_dirs) {
    std::unordered_set<std::string> hidden;
    if (!hidden_dirs || !*hidden_dirs) return hidden;
    std::string list(hidden_dirs);
    size_t pos = 0;
    while (pos <= list.size()) {
        size_t end = list.find_first_of(";,", pos);
        if (end == std::string::npos) end = list.size();
        std::string item = list.substr(pos, end - pos);
        size_t a = item.find_first_not_of(" \t\r\n");
        size_t b = item.find_last_not_of(" \t\r\n");
        if (a != std::string::npos) {
            item = item.substr(a, b - a + 1);
            if (!item.empty()) hidden.insert(np_folder_lower(item));
        }
        if (end >= list.size()) break;
        pos = end + 1;
    }
    return hidden;
}

static bool np_folder_is_directory(const fs::directory_entry& de) {
    std::error_code ec;
    if (de.is_directory(ec)) return true;
    DWORD attrs = GetFileAttributesW(de.path().c_str());
    return attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) != 0;
}

struct NpFolderEntry {
    std::string name;
    fs::path path;
    bool is_dir;
};

EXPORT char* np_folder_list(const char* folder, const char* hidden_dirs, int* out_len) {
    if (out_len) *out_len = 0;
    if (!folder || !*folder) return dup_string("{\"ok\":false,\"entries\":[]}", out_len);
    std::error_code ec;
    fs::path root = np_folder_from_utf8(folder);
    root = fs::absolute(root, ec).lexically_normal();
    if (ec || !fs::is_directory(root, ec)) return dup_string("{\"ok\":false,\"entries\":[]}", out_len);
    std::unordered_set<std::string> hidden = np_folder_parse_hidden(hidden_dirs);
    std::vector<NpFolderEntry> entries;
    fs::directory_iterator it(root, fs::directory_options::skip_permission_denied, ec);
    fs::directory_iterator end;
    if (ec) return dup_string("{\"ok\":false,\"entries\":[]}", out_len);
    for (; it != end; it.increment(ec)) {
        if (ec) { ec.clear(); continue; }
        const fs::directory_entry& de = *it;
        std::string name = np_folder_to_utf8(de.path().filename());
        if (name.empty()) continue;
        bool is_dir = np_folder_is_directory(de);
        if (is_dir && hidden.count(np_folder_lower(name))) continue;
        entries.push_back({name, de.path(), is_dir});
    }
    std::sort(entries.begin(), entries.end(), [](const NpFolderEntry& a, const NpFolderEntry& b) {
        if (a.is_dir != b.is_dir) return a.is_dir > b.is_dir;
        std::string la = np_folder_lower(a.name);
        std::string lb = np_folder_lower(b.name);
        if (la != lb) return la < lb;
        return a.name < b.name;
    });
    std::string root_path = np_folder_to_utf8(root);
    std::string root_name = np_folder_to_utf8(root.filename());
    if (root_name.empty()) root_name = root_path;
    std::string json = "{\"ok\":true,\"path\":\"" + np_json_escape(root_path) +
                       "\",\"name\":\"" + np_json_escape(root_name) + "\",\"entries\":[";
    for (size_t i = 0; i < entries.size(); i++) {
        if (i) json += ",";
        json += "{\"name\":\"" + np_json_escape(entries[i].name) +
                "\",\"path\":\"" + np_json_escape(np_folder_to_utf8(entries[i].path)) +
                "\",\"is_dir\":" + (entries[i].is_dir ? "true" : "false") + "}";
    }
    json += "]}";
    return dup_string(json, out_len);
}

EXPORT char* np_folder_search(const char* folder, const char* query, const char* hidden_dirs,
                              int max_results, int* out_truncated, int* out_len) {
    if (out_truncated) *out_truncated = 0;
    if (out_len) *out_len = 0;
    if (!folder || !*folder || !query || !*query) return dup_string("{\"ok\":false,\"matches\":[]}", out_len);
    std::error_code ec;
    fs::path root = np_folder_from_utf8(folder);
    root = fs::absolute(root, ec).lexically_normal();
    if (ec || !fs::is_directory(root, ec)) return dup_string("{\"ok\":false,\"matches\":[]}", out_len);
    int limit = max_results > 0 ? max_results : 500;
    std::unordered_set<std::string> hidden = np_folder_parse_hidden(hidden_dirs);
    std::string qlow = np_folder_lower(std::string(query));
    std::vector<NpFolderEntry> matches;
    int truncated = 0;
    fs::recursive_directory_iterator it(root, fs::directory_options::skip_permission_denied, ec);
    fs::recursive_directory_iterator end;
    if (ec) return dup_string("{\"ok\":false,\"matches\":[]}", out_len);
    for (; it != end; it.increment(ec)) {
        if (ec) { ec.clear(); continue; }
        const fs::directory_entry& de = *it;
        std::string name = np_folder_to_utf8(de.path().filename());
        if (name.empty()) continue;
        if (np_folder_is_directory(de)) {
            if (hidden.count(np_folder_lower(name))) it.disable_recursion_pending();
            continue;
        }
        if (!de.is_regular_file(ec)) continue;
        if (np_folder_lower(name).find(qlow) == std::string::npos) continue;
        fs::path rel = de.path().lexically_relative(root);
        if (rel.empty()) rel = de.path().filename();
        rel.make_preferred();
        matches.push_back({np_folder_to_utf8(rel), de.path(), false});
        if ((int)matches.size() >= limit) { truncated = 1; break; }
    }
    std::sort(matches.begin(), matches.end(), [](const NpFolderEntry& a, const NpFolderEntry& b) {
        std::string la = np_folder_lower(a.name);
        std::string lb = np_folder_lower(b.name);
        if (la != lb) return la < lb;
        return a.name < b.name;
    });
    std::string json = "{\"ok\":true,\"matches\":[";
    for (size_t i = 0; i < matches.size(); i++) {
        if (i) json += ",";
        json += "{\"name\":\"" + np_json_escape(matches[i].name) +
                "\",\"path\":\"" + np_json_escape(np_folder_to_utf8(matches[i].path)) +
                "\",\"is_dir\":false}";
    }
    json += "],\"truncated\":" + std::string(truncated ? "true" : "false") + "}";
    if (out_truncated) *out_truncated = truncated;
    return dup_string(json, out_len);
}

EXPORT int np_fs_create(const char* path, int is_dir) {
    if (!path || !*path) return 1;
    fs::path p = np_folder_from_utf8(path);
    std::error_code ec;
    if (fs::exists(p, ec)) return 2;
    if (is_dir) {
        if (fs::create_directory(p, ec) && !ec) return 0;
        return ec && ec != std::errc::file_exists ? 3 : 2;
    }
    HANDLE h = CreateFileW(p.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD err = GetLastError();
        return (err == ERROR_FILE_EXISTS || err == ERROR_ALREADY_EXISTS) ? 2 : 3;
    }
    CloseHandle(h);
    return 0;
}

EXPORT int np_fs_rename(const char* old_path, const char* new_path) {
    if (!old_path || !*old_path || !new_path || !*new_path) return 1;
    fs::path a = np_folder_from_utf8(old_path);
    fs::path b = np_folder_from_utf8(new_path);
    std::error_code ec;
    if (!fs::exists(a, ec)) return 4;
    ec.clear();
    if (fs::exists(b, ec)) return 2;
    ec.clear();
    fs::rename(a, b, ec);
    if (ec) return 3;
    return 0;
}

EXPORT int np_fs_delete_recycle(const char* path) {
    if (!path || !*path) return 1;
    fs::path p = np_folder_from_utf8(path);
    std::error_code ec;
    if (!fs::exists(p, ec)) return 4;
    std::wstring wpath = p.lexically_normal().wstring();
    if (wpath.size() >= 2) {
        std::wstring root = p.root_path().wstring();
        UINT drive_type = GetDriveTypeW(root.empty() ? nullptr : root.c_str());
        if (drive_type != DRIVE_FIXED) return 6;
    }
    std::vector<wchar_t> from(wpath.begin(), wpath.end());
    from.push_back(L'\0');
    from.push_back(L'\0');
    SHFILEOPSTRUCTW op = {};
    op.wFunc = FO_DELETE;
    op.pFrom = from.data();
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING;
    HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    int rc = SHFileOperationW(&op);
    if (SUCCEEDED(hr)) CoUninitialize();
    if (rc != 0) return 10 + rc;
    if (op.fAnyOperationsAborted) return 5;
    return 0;
}

EXPORT char* np_line_op(const char* text, int line, int op, int* out_line, int* out_len) {
    if (out_line) *out_line = line;
    if (out_len) *out_len = 0;
    if (!text) return nullptr;
    std::string s(text);
    bool trailing_nl = (!s.empty() && s.back() == '\n');
    std::vector<std::string> lines;
    size_t pos = 0;
    while (pos <= s.size()) {
        size_t e = s.find('\n', pos);
        if (e == std::string::npos) { lines.push_back(s.substr(pos)); break; }
        lines.push_back(s.substr(pos, e - pos));
        pos = e + 1;
        if (pos == s.size()) { lines.push_back(""); break; }
    }
    int count = (int)lines.size() - (trailing_nl ? 1 : 0);
    if (count < 1) count = 1;
    if (line < 1 || line > count) return dup_string(s, out_len);
    int idx = line - 1;
    if (op == 0) {
        if (idx == 0) return dup_string(s, out_len);
        std::swap(lines[idx - 1], lines[idx]);
        if (out_line) *out_line = line - 1;
    } else if (op == 1) {
        if (idx >= count - 1) return dup_string(s, out_len);
        std::swap(lines[idx], lines[idx + 1]);
        if (out_line) *out_line = line + 1;
    } else if (op == 2) {
        lines.insert(lines.begin() + idx + 1, lines[idx]);
        if (out_line) *out_line = line + 1;
    } else if (op == 3) {
        if (count <= 1) {
            if (out_line) *out_line = 1;
            return dup_string("", out_len);
        }
        lines.erase(lines.begin() + idx);
        if (out_line) *out_line = std::min(line, count - 1);
    }
    std::string res;
    for (size_t i = 0; i < lines.size(); i++) {
        if (i) res += '\n';
        res += lines[i];
    }
    return dup_string(res, out_len);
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

EXPORT char* np_sort_lines(const char* text, int ascending, int ignore_case, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::vector<std::string> lines = split_string_lines(text);
    auto lower = [](std::string s){ for (auto& c : s) c = (char)::tolower((unsigned char)c); return s; };
    std::stable_sort(lines.begin(), lines.end(),
        [&](const std::string& a, const std::string& b) {
            std::string ka = ignore_case ? lower(a) : a;
            std::string kb = ignore_case ? lower(b) : b;
            return ascending ? (ka < kb) : (ka > kb);
        });
    std::string res;
    for (size_t i = 0; i < lines.size(); i++) { if (i) res += '\n'; res += lines[i]; }
    return dup_string(res, out_len);
}

EXPORT char* np_remove_duplicate_lines(const char* text, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::vector<std::string> lines = split_string_lines(text);
    std::unordered_set<std::string> seen;
    std::vector<std::string> uniq;
    seen.reserve(lines.size());
    for (auto& l : lines) if (seen.insert(l).second) uniq.push_back(l);
    std::string res;
    for (size_t i = 0; i < uniq.size(); i++) { if (i) res += '\n'; res += uniq[i]; }
    return dup_string(res, out_len);
}

EXPORT char* np_toggle_comment(const char* text, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::vector<std::string> lines = split_string_lines(text);
    bool all_commented = true;
    bool has_non_empty = false;
    for (auto& line : lines) {
        size_t first = line.find_first_not_of(" \t");
        if (first != std::string::npos) {
            has_non_empty = true;
            if (line.compare(first, 2, "//") != 0) all_commented = false;
        }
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
        if (i + 1 < lines.size()) res += '\n';
    }
    return dup_string(res, out_len);
}

EXPORT char* np_toggle_block_comment(const char* text, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::string s(text);
    auto is_ws = [](unsigned char c) {
        return c == ' ' || c == '\t' || c == '\r' || c == '\n';
    };
    size_t L = 0;
    while (L < s.size() && is_ws((unsigned char)s[L])) L++;
    size_t R = s.size();
    while (R > L && is_ws((unsigned char)s[R - 1])) R--;
    if (L >= R) {
        std::string out = s.substr(0, L) + "/* */" + s.substr(R);
        return dup_string(out, out_len);
    }
    std::string lead = s.substr(0, L);
    std::string trail = s.substr(R);
    std::string core = s.substr(L, R - L);
    bool wrapped = core.size() >= 4 &&
                   core.compare(0, 2, "/*") == 0 &&
                   core.compare(core.size() - 2, 2, "*/") == 0;
    std::string out_core;
    if (wrapped) {
        std::string inner = core.substr(2, core.size() - 4);
        if (!inner.empty() && inner.front() == ' ') inner.erase(0, 1);
        if (!inner.empty() && inner.back() == ' ') inner.pop_back();
        out_core = inner;
    } else {
        out_core = "/* " + core + " */";
    }
    std::string out = lead + out_core + trail;
    return dup_string(out, out_len);
}

static uint32_t np_decode_utf8_cp(const std::string& s, size_t pos, size_t& len) {
    len = 0;
    if (pos >= s.size()) return 0;
    unsigned char c = (unsigned char)s[pos];
    if (c < 0x80) { len = 1; return c; }
    int n = 0;
    uint32_t cp = 0;
    if ((c & 0xE0) == 0xC0) { n = 2; cp = c & 0x1F; }
    else if ((c & 0xF0) == 0xE0) { n = 3; cp = c & 0x0F; }
    else if ((c & 0xF8) == 0xF0) { n = 4; cp = c & 0x07; }
    else { len = 1; return c; }
    if (pos + (size_t)n > s.size()) { len = 1; return c; }
    for (int i = 1; i < n; i++) {
        unsigned char cc = (unsigned char)s[pos + (size_t)i];
        if ((cc & 0xC0) != 0x80) { len = 1; return c; }
        cp = (cp << 6) | (cc & 0x3F);
    }
    len = (size_t)n;
    return cp;
}

static uint32_t np_prev_utf8_cp(const std::string& s, size_t pos, size_t& len) {
    len = 0;
    if (pos == 0 || pos > s.size()) return 0;
    size_t start = pos - 1;
    while (start > 0 && ((unsigned char)s[start] & 0xC0) == 0x80 && pos - start < 4) start--;
    size_t l = 0;
    uint32_t cp = np_decode_utf8_cp(s, start, l);
    if (l > 0 && start + l == pos) {
        len = l;
        return cp;
    }
    len = 1;
    return (unsigned char)s[pos - 1];
}

static bool np_is_word_cp(uint32_t cp) {
    if (cp < 0x80) {
        return (cp >= '0' && cp <= '9') || (cp >= 'A' && cp <= 'Z') ||
               (cp >= 'a' && cp <= 'z') || cp == '_';
    }
    return (cp >= 0x00C0 && cp <= 0x02AF && cp != 0x00D7 && cp != 0x00F7) ||
           (cp >= 0x0370 && cp <= 0x052F) || (cp >= 0x0590 && cp <= 0x06FF) ||
           (cp >= 0x0900 && cp <= 0x0DFF) || (cp >= 0x0E00 && cp <= 0x0E7F) ||
           (cp >= 0x1E00 && cp <= 0x1FFF) ||
           (cp >= 0xFF10 && cp <= 0xFF19) || (cp >= 0xFF21 && cp <= 0xFF3A) ||
           (cp >= 0xFF41 && cp <= 0xFF5A);
}

static int* np_find_word_impl(const std::string& src, const std::string& pattern, int* out_count) {
    if (out_count) *out_count = 0;
    if (src.empty() || pattern.empty()) return nullptr;
    std::vector<int> idx = build_char_index(src);
    size_t first_len = 0;
    uint32_t first_cp = np_decode_utf8_cp(pattern, 0, first_len);
    size_t last_len = 0;
    uint32_t last_cp = np_prev_utf8_cp(pattern, pattern.size(), last_len);
    bool left_word = np_is_word_cp(first_cp);
    bool right_word = np_is_word_cp(last_cp);
    std::vector<int> out;
    size_t pos = 0;
    while (pos <= src.size()) {
        size_t s = src.find(pattern, pos);
        if (s == std::string::npos) break;
        size_t e = s + pattern.size();
        bool ok = true;
        if (ok && left_word && s > 0) {
            size_t plen = 0;
            uint32_t prev_cp = np_prev_utf8_cp(src, s, plen);
            if (np_is_word_cp(prev_cp)) ok = false;
        }
        if (ok && right_word && e < src.size()) {
            size_t nlen = 0;
            uint32_t next_cp = np_decode_utf8_cp(src, e, nlen);
            if (np_is_word_cp(next_cp)) ok = false;
        }
        if (ok) {
            out.push_back(idx[s]);
            out.push_back(idx[e]);
        }
        pos = e;
    }
    if (out.empty()) return nullptr;
    *out_count = (int)out.size();
    int* r = (int*)malloc(out.size() * sizeof(int));
    if (!r) { *out_count = 0; return nullptr; }
    memcpy(r, out.data(), out.size() * sizeof(int));
    return r;
}


static bool np_py_space_cp(uint32_t cp) {
    if (cp == ' ' || cp == '\t' || cp == '\n' || cp == '\r' || cp == '\v' || cp == '\f') return true;
    if (cp == 0x85 || cp == 0xA0 || cp == 0x1680) return true;
    if (cp >= 0x2000 && cp <= 0x200A) return true;
    if (cp == 0x2028 || cp == 0x2029 || cp == 0x202F || cp == 0x205F || cp == 0x3000) return true;
    return false;
}

static int np_utf8_cp_count(const std::string& s) {
    size_t p = 0;
    int cnt = 0;
    while (p < s.size()) {
        size_t l = 0;
        np_decode_utf8_cp(s, p, l);
        if (l == 0) break;
        p += l;
        cnt++;
    }
    return cnt;
}

EXPORT int* np_word_highlight(const char* text, const char* word, int max_chars, int max_word_len, int* out_count) {
    if (out_count) *out_count = 0;
    if (!text || !word || !*word) return nullptr;
    std::string src(text), tok(word);
    if (tok.find('\n') != std::string::npos || tok.find('\r') != std::string::npos) return nullptr;
    bool all_ws = true;
    size_t p = 0;
    while (p < tok.size()) {
        size_t l = 0;
        uint32_t cp = np_decode_utf8_cp(tok, p, l);
        if (l == 0) break;
        if (!np_py_space_cp(cp)) { all_ws = false; break; }
        p += l;
    }
    if (all_ws) return nullptr;
    if (max_word_len > 0 && np_utf8_cp_count(tok) > max_word_len) return nullptr;
    if (max_chars > 0 && np_utf8_cp_count(src) > max_chars) return nullptr;
    return np_find_word_impl(src, tok, out_count);
}

EXPORT int* np_scan_whitespace_mapped(const char* text, int start_line, int start_col, int* out_count) {
    if (out_count) *out_count = 0;
    if (!text) return nullptr;
    std::string s(text);
    if (start_line < 1) start_line = 1;
    if (start_col < 0) start_col = 0;
    std::vector<int> out;
    int line = start_line, col = start_col;
    int run_kind = -1, run_l = 0, run_c = 0;
    auto flush_run = [&](int end_l, int end_c) {
        if (run_kind < 0) return;
        out.push_back(run_l);
        out.push_back(run_c);
        out.push_back(end_l);
        out.push_back(end_c);
        out.push_back(run_kind);
        run_kind = -1;
    };
    size_t p = 0;
    while (p < s.size()) {
        size_t l = 0;
        uint32_t cp = np_decode_utf8_cp(s, p, l);
        if (l == 0) {
            flush_run(line, col);
            p++;
            col++;
            continue;
        }
        int kind = cp == ' ' ? 0 : (cp == '\t' ? 1 : (cp == '\n' ? 2 : -1));
        if (kind >= 0) {
            if (run_kind != kind) {
                flush_run(line, col);
                run_kind = kind;
                run_l = line;
                run_c = col;
            }
        } else {
            flush_run(line, col);
        }
        if (cp == '\n') {
            line++;
            col = 0;
        } else {
            col++;
        }
        p += l;
    }
    flush_run(line, col);
    if (out.empty()) return nullptr;
    *out_count = (int)out.size();
    int* r = (int*)malloc(out.size() * sizeof(int));
    if (!r) { *out_count = 0; return nullptr; }
    memcpy(r, out.data(), out.size() * sizeof(int));
    return r;
}

struct NpWordSession {
    std::string token;
    bool left_word;
    bool right_word;
    int next_line;
};

EXPORT void* np_word_session_create(const char* word) {
    if (!word || !*word) return nullptr;
    std::string tok(word);
    if (tok.find('\n') != std::string::npos || tok.find('\r') != std::string::npos) return nullptr;
    bool all_ws = true;
    size_t p = 0;
    while (p < tok.size()) {
        size_t l = 0;
        uint32_t cp = np_decode_utf8_cp(tok, p, l);
        if (l == 0) { all_ws = false; break; }
        if (!np_py_space_cp(cp)) all_ws = false;
        p += l;
    }
    if (all_ws) return nullptr;
    if (np_utf8_cp_count(tok) > 64) return nullptr;
    size_t first_len = 0, last_len = 0;
    uint32_t first_cp = np_decode_utf8_cp(tok, 0, first_len);
    uint32_t last_cp = np_prev_utf8_cp(tok, tok.size(), last_len);
    NpWordSession* s = new NpWordSession();
    s->token = tok;
    s->left_word = np_is_word_cp(first_cp);
    s->right_word = np_is_word_cp(last_cp);
    s->next_line = 1;
    return (void*)s;
}

EXPORT int* np_word_session_feed(void* handle, const char* text, int chunk_lines, int* out_count) {
    if (out_count) *out_count = 0;
    if (!handle || !text || chunk_lines <= 0) return nullptr;
    NpWordSession* s = (NpWordSession*)handle;
    std::string src(text);
    if (src.empty()) {
        s->next_line += chunk_lines;
        return nullptr;
    }
    int start_line = s->next_line;
    std::vector<int> idx = build_char_index(src);
    std::vector<int> line_starts;
    line_starts.push_back(0);
    for (size_t b = 0; b < src.size(); b++) {
        if (src[b] == '\n') line_starts.push_back(idx[b + 1]);
    }
    int char_total = idx[src.size()];
    std::vector<int> out;
    const std::string& pat = s->token;
    size_t pos = 0;
    while (pos <= src.size()) {
        size_t st = src.find(pat, pos);
        if (st == std::string::npos) break;
        size_t en = st + pat.size();
        bool ok = true;
        if (ok && s->left_word && st > 0) {
            size_t plen = 0;
            uint32_t prev_cp = np_prev_utf8_cp(src, st, plen);
            if (np_is_word_cp(prev_cp)) ok = false;
        }
        if (ok && s->right_word && en < src.size()) {
            size_t nlen = 0;
            uint32_t next_cp = np_decode_utf8_cp(src, en, nlen);
            if (np_is_word_cp(next_cp)) ok = false;
        }
        if (ok) {
            int l1 = 0, c1 = 0, l2 = 0, c2 = 0;
            map_char_pos(idx[st], char_total, line_starts, l1, c1);
            map_char_pos(idx[en], char_total, line_starts, l2, c2);
            out.push_back(start_line + l1);
            out.push_back(c1);
            out.push_back(start_line + l2);
            out.push_back(c2);
        }
        pos = en;
    }
    s->next_line += chunk_lines;
    if (out.empty()) return nullptr;
    *out_count = (int)out.size();
    int* r = (int*)malloc(out.size() * sizeof(int));
    if (!r) { *out_count = 0; return nullptr; }
    memcpy(r, out.data(), out.size() * sizeof(int));
    return r;
}

EXPORT void np_word_session_destroy(void* handle) {
    if (!handle) return;
    delete (NpWordSession*)handle;
}

struct NpBracketSession {
    char open_ch;
    char close_ch;
    int direction;
    int depth;
    bool matched;
    int match_line;
    int match_col;
};

EXPORT void* np_bracket_session_create(const char* open_ch, const char* close_ch, int direction) {
    if (!open_ch || !*open_ch || !close_ch || !*close_ch) return nullptr;
    NpBracketSession* s = new NpBracketSession();
    s->open_ch = open_ch[0];
    s->close_ch = close_ch[0];
    s->direction = direction < 0 ? -1 : 1;
    s->depth = 1;
    s->matched = false;
    s->match_line = 0;
    s->match_col = 0;
    return (void*)s;
}

EXPORT int* np_bracket_session_feed(void* handle, const char* text, int start_line, int start_col, int* out_count) {
    if (out_count) *out_count = 0;
    if (!handle || !text) return nullptr;
    NpBracketSession* s = (NpBracketSession*)handle;
    if (s->matched) return nullptr;
    std::string src(text);
    if (src.empty()) return nullptr;
    if (start_line < 1) start_line = 1;
    if (start_col < 0) start_col = 0;
    struct NpBpPos { int line; int col; char ch; };
    std::vector<NpBpPos> pos;
    pos.reserve(src.size());
    int line = start_line, col = start_col;
    size_t p = 0;
    while (p < src.size()) {
        size_t l = 0;
        uint32_t cp = np_decode_utf8_cp(src, p, l);
        if (l == 0) l = 1;
        char c = src[p];
        pos.push_back({line, col, c});
        if (cp == '\n') {
            line++;
            col = 0;
        } else {
            col++;
        }
        p += l;
    }
    auto consume = [&](const NpBpPos& pp) -> bool {
        char c = pp.ch;
        if (s->direction > 0) {
            if (c == s->open_ch) s->depth++;
            else if (c == s->close_ch) s->depth--;
        } else {
            if (c == s->close_ch) s->depth++;
            else if (c == s->open_ch) s->depth--;
        }
        if (s->depth <= 0) {
            s->matched = true;
            s->match_line = pp.line;
            s->match_col = pp.col;
            return true;
        }
        return false;
    };
    if (s->direction > 0) {
        for (const auto& pp : pos) {
            if (pp.ch != s->open_ch && pp.ch != s->close_ch) continue;
            if (consume(pp)) break;
        }
    } else {
        for (size_t i = pos.size(); i > 0; i--) {
            const auto& pp = pos[i - 1];
            if (pp.ch != s->open_ch && pp.ch != s->close_ch) continue;
            if (consume(pp)) break;
        }
    }
    if (!s->matched) return nullptr;
    int* res = (int*)malloc(2 * sizeof(int));
    if (!res) return nullptr;
    res[0] = s->match_line;
    res[1] = s->match_col;
    *out_count = 2;
    return res;
}

EXPORT void np_bracket_session_destroy(void* handle) {
    if (!handle) return;
    delete (NpBracketSession*)handle;
}

struct NpFoldRange { int cs, ce, tid, fold; };

EXPORT int* np_compute_folds(
    const char* use_text,
    const char* lang_name,
    const int* ranges, int range_count,
    const int* old_folds_flat, int old_fold_count,
    int delta, int old_k, int start_line, int end_line, int total_lines,
    int full, int reached_end,
    int* out_count, int* out_unresolved)
{
    if (out_count) *out_count = 0;
    if (out_unresolved) *out_unresolved = 0;
    (void)total_lines;
    std::string s = use_text ? use_text : "";
    std::vector<uint32_t> cps;
    cps.reserve(s.size());
    size_t p = 0;
    while (p < s.size()) {
        size_t l = 0;
        uint32_t cp = np_decode_utf8_cp(s, p, l);
        if (l == 0) break;
        cps.push_back(cp);
        p += l;
    }
    std::string lang = lang_name ? lang_name : "";
    std::map<int, int> old_folds;
    for (int i = 0; i < old_fold_count; i++) {
        old_folds[old_folds_flat[i * 2]] = old_folds_flat[i * 2 + 1];
    }
    std::map<int, int> win_folds;
    std::vector<int> fold_stack;
    std::map<int, int> seeded_ends;
    bool is_full = full != 0;
    bool reached = reached_end != 0;

    if (!is_full && lang != "Python") {
        for (const auto& kv : old_folds) {
            if (kv.first < start_line && kv.second >= start_line) {
                fold_stack.push_back(kv.first);
                seeded_ends[kv.first] = kv.second;
            }
        }
    }
    std::vector<NpFoldRange> rs;
    rs.reserve(range_count > 0 ? (size_t)range_count : 0);
    for (int i = 0; i < range_count; i++) {
        NpFoldRange r{ranges[i * 4], ranges[i * 4 + 1], ranges[i * 4 + 2], ranges[i * 4 + 3]};
        if (r.fold != 0) rs.push_back(r);
    }
    std::stable_sort(rs.begin(), rs.end(), [](const NpFoldRange& a, const NpFoldRange& b) {
        return a.cs < b.cs;
    });
    std::vector<int> nl_prefix(cps.size() + 1, 0);
    for (size_t i = 0; i < cps.size(); i++) {
        nl_prefix[i + 1] = nl_prefix[i] + (cps[i] == '\n' ? 1 : 0);
    }
    for (const auto& r : rs) {
        int cs = r.cs < 0 ? 0 : (r.cs > (int)cps.size() ? (int)cps.size() : r.cs);
        int line_no = start_line + nl_prefix[cs];
        if (line_no > end_line) continue;
        if (r.fold == 1) {
            fold_stack.push_back(line_no);
        } else if (r.fold == -1) {
            if (!fold_stack.empty()) {
                int sline = fold_stack.back();
                fold_stack.pop_back();
                if (sline < line_no) win_folds[sline] = line_no;
            }
        } else if (r.fold == 2) {
            if (!fold_stack.empty()) {
                int sline = fold_stack.back();
                fold_stack.pop_back();
                if (sline < line_no) win_folds[sline] = line_no;
                fold_stack.push_back(line_no);
            }
        }
    }
    std::vector<int> py_open;
    if (lang == "Python") {
        std::vector<std::pair<int, int>> indent_stack;
        int max_lines = end_line - start_line + 1;
        int line_idx = 0;
        size_t start = 0;
        while (line_idx < max_lines) {
            size_t e = start;
            while (e < cps.size() && cps[e] != '\n') e++;
            size_t st = start;
            while (st < e && (cps[st] == ' ' || cps[st] == '\t')) st++;
            if (st < e) {
                int indent = (int)(st - start);
                int cur_line = start_line + line_idx;
                while (!indent_stack.empty() && indent <= indent_stack.back().second) {
                    int sline = indent_stack.back().first;
                    indent_stack.pop_back();
                    int end_f = cur_line - 1;
                    if (sline < end_f) win_folds[sline] = end_f;
                }
                size_t hash = e;
                for (size_t k = st; k < e; k++) {
                    if (cps[k] == '#') { hash = k; break; }
                }
                size_t rend = hash;
                while (rend > st && np_py_space_cp(cps[rend - 1])) rend--;
                if (rend > st && cps[rend - 1] == ':') {
                    indent_stack.push_back({cur_line, indent});
                }
            }
            if (e >= cps.size()) break;
            start = e + 1;
            line_idx++;
        }
        for (const auto& pr : indent_stack) py_open.push_back(pr.first);
    }
    bool unresolved = false;
    for (int sline : fold_stack) {
        if (sline < start_line) {
            auto it = seeded_ends.find(sline);
            if (it != seeded_ends.end()) {
                int old_end = it->second;
                int mapped_end = old_end >= start_line ? old_end + delta : old_end;
                if (mapped_end > end_line) {
                    if (sline < mapped_end) win_folds[sline] = mapped_end;
                } else if (!reached) {
                    unresolved = true;
                }
            }
        } else {
            int old_s = sline - delta;
            auto it = (!is_full && old_s >= 1) ? old_folds.find(old_s) : old_folds.end();
            int old_end = (it != old_folds.end()) ? it->second : -1;
            if (it != old_folds.end() && old_end > old_k) {
                int mapped_end = old_end + delta;
                if (sline < mapped_end) win_folds[sline] = mapped_end;
            } else if (reached) {
            } else {
                unresolved = true;
            }
        }
    }
    for (int sline : py_open) {
        if (sline < start_line) continue;
        int old_s = sline - delta;
        auto it = (!is_full && old_s >= 1) ? old_folds.find(old_s) : old_folds.end();
        if (it != old_folds.end() && it->second > old_k) {
            int mapped_end = it->second + delta;
            if (sline < mapped_end) {
                if (win_folds.find(sline) == win_folds.end()) win_folds[sline] = mapped_end;
            }
        }
    }
    std::map<int, int> final_folds;
    if (!is_full) {
        for (const auto& kv : old_folds) {
            int os_line = kv.first;
            int oe_line = kv.second;
            if (os_line < start_line) {
                if (oe_line < start_line) {
                    final_folds[os_line] = oe_line;
                } else if (seeded_ends.find(os_line) == seeded_ends.end() && win_folds.find(os_line) == win_folds.end()) {
                    int mapped_end = oe_line >= start_line ? oe_line + delta : oe_line;
                    if (os_line < mapped_end) final_folds[os_line] = mapped_end;
                }
            } else if (os_line > old_k) {
                int ns = os_line + delta;
                int ne = oe_line + delta;
                if (ns < ne) final_folds[ns] = ne;
            }
        }
        for (const auto& kv : win_folds) final_folds[kv.first] = kv.second;
    } else {
        final_folds = win_folds;
    }
    if (out_unresolved) *out_unresolved = unresolved ? 1 : 0;
    if (final_folds.empty()) return nullptr;
    std::vector<int> out;
    out.reserve(final_folds.size() * 2);
    for (const auto& kv : final_folds) {
        out.push_back(kv.first);
        out.push_back(kv.second);
    }
    *out_count = (int)out.size();
    int* r = (int*)malloc(out.size() * sizeof(int));
    if (!r) { *out_count = 0; return nullptr; }
    memcpy(r, out.data(), out.size() * sizeof(int));
    return r;
}

struct NpHighlightSession {
    std::string filename;
    std::string forced;
    NpLangId lang;
    int udl_id;
    NpLexerState state;
    int next_line;
    std::vector<NpLexerState> line_states;
    std::map<int, int> folds;
    std::vector<int> fold_stack;
    std::vector<std::pair<int, int>> py_indent_stack;
    std::vector<int> folds_flat;
    bool folds_dirty;
};

EXPORT void* np_highlight_session_create(const char* filename, const char* forced_lang) {
    std::string fn = filename ? filename : "";
    std::string fl = forced_lang ? forced_lang : "";
    const NpUdlDef* udl = np_udl_resolve(fn, fl);
    NpLangId lang = udl ? NP_LANG_TEXT : np_detect_lang(fn, fl);
    NpHighlightSession* s = new NpHighlightSession();
    s->filename = fn;
    s->forced = fl;
    s->lang = lang;
    s->udl_id = udl ? udl->id : 0;
    s->state = np_make_initial_state(udl ? 0 : (int)lang);
    s->next_line = 1;
    s->folds_dirty = true;
    return (void*)s;
}

EXPORT int* np_highlight_session_feed(void* handle, const char* text, int chunk_lines, int* out_count) {
    if (out_count) *out_count = 0;
    if (!handle || !text || chunk_lines <= 0) return nullptr;
    NpHighlightSession* s = (NpHighlightSession*)handle;
    std::string src(text);
    int start_line = s->next_line;
    int end_line = start_line + chunk_lines - 1;

    NpLexerState st = s->state;
    std::vector<NpRangeEx> ranges;
    std::vector<NpLexerState> chunk_states;
    const NpUdlDef* udl = np_udl_by_id(s->udl_id);
    if (udl) {
        st.lang_id = 0;
        if (!(st.in_block_comment || st.in_multi_string))
            st.at_line_start = 1;
        np_highlight_udl(src, 0, src.size(), *udl, st, ranges, chunk_states);
    } else {
        st.lang_id = (int)s->lang;
        if (!(st.in_block_comment || st.in_raw_string || st.in_multi_string))
            st.at_line_start = 1;
        np_run_syntax_highlighter(src, s->lang, st, ranges, chunk_states);
    }
    s->state = st;

    int have = std::min((int)chunk_states.size(), chunk_lines);
    for (int i = 0; i < have; i++) s->line_states.push_back(chunk_states[i]);
    if (have < chunk_lines) {
        NpLexerState pad = have > 0 ? chunk_states[have - 1] : st;
        for (int i = have; i < chunk_lines; i++) s->line_states.push_back(pad);
    }

    std::vector<int> idx = build_char_index(src);
    std::vector<int> line_starts;
    line_starts.reserve((size_t)chunk_lines + 2);
    line_starts.push_back(0);
    for (size_t b = 0; b < src.size(); b++) {
        if (src[b] == '\n') line_starts.push_back(idx[b + 1]);
    }
    int char_total = idx[src.size()];

    std::vector<int> out;
    out.reserve(ranges.size() * 5);
    for (const auto& r : ranges) {
        if (r.start >= r.end || r.end > src.size()) continue;
        int cs = idx[r.start];
        int ce = idx[r.end];
        if (ce <= cs) continue;
        int l1 = 0, c1 = 0, l2 = 0, c2 = 0;
        map_char_pos(cs, char_total, line_starts, l1, c1);
        map_char_pos(ce, char_total, line_starts, l2, c2);
        out.push_back(start_line + l1);
        out.push_back(c1);
        out.push_back(start_line + l2);
        out.push_back(c2);
        out.push_back(r.tag);
    }

    if (s->lang == NP_LANG_PYTHON) {
        std::vector<uint32_t> cps;
        cps.reserve(src.size());
        size_t p = 0;
        while (p < src.size()) {
            size_t l = 0;
            uint32_t cp = np_decode_utf8_cp(src, p, l);
            if (l == 0) break;
            cps.push_back(cp);
            p += l;
        }
        size_t line_start = 0;
        int line_idx = 0;
        while (line_idx < chunk_lines) {
            size_t e = line_start;
            while (e < cps.size() && cps[e] != '\n') e++;
            size_t stc = line_start;
            while (stc < e && (cps[stc] == ' ' || cps[stc] == '\t')) stc++;
            if (stc < e) {
                int indent = (int)(stc - line_start);
                int cur_line = start_line + line_idx;
                while (!s->py_indent_stack.empty() && indent <= s->py_indent_stack.back().second) {
                    int sline = s->py_indent_stack.back().first;
                    s->py_indent_stack.pop_back();
                    int end_f = cur_line - 1;
                    if (sline < end_f) s->folds[sline] = end_f;
                }
                size_t hash_pos = e;
                for (size_t k = stc; k < e; k++) {
                    if (cps[k] == '#') { hash_pos = k; break; }
                }
                size_t rend = hash_pos;
                while (rend > stc && np_py_space_cp(cps[rend - 1])) rend--;
                if (rend > stc && cps[rend - 1] == ':')
                    s->py_indent_stack.push_back({cur_line, indent});
            }
            if (e >= cps.size()) break;
            line_start = e + 1;
            line_idx++;
        }
    } else if (!ranges.empty()) {
        std::vector<NpRangeEx> fr;
        fr.reserve(ranges.size());
        for (const auto& r : ranges) {
            if (r.fold != 0 && r.start < r.end && r.end <= src.size()) fr.push_back(r);
        }
        std::stable_sort(fr.begin(), fr.end(), [&](const NpRangeEx& a, const NpRangeEx& b) {
            return idx[a.start] < idx[b.start];
        });
        for (const auto& r : fr) {
            int li = 0, col = 0;
            map_char_pos(idx[r.start], char_total, line_starts, li, col);
            int line_no = start_line + li;
            if (line_no > end_line) continue;
            if (r.fold == 1) {
                s->fold_stack.push_back(line_no);
            } else if (r.fold == -1) {
                if (!s->fold_stack.empty()) {
                    int sline = s->fold_stack.back();
                    s->fold_stack.pop_back();
                    if (sline < line_no) s->folds[sline] = line_no;
                }
            } else if (r.fold == 2) {
                if (!s->fold_stack.empty()) {
                    int sline = s->fold_stack.back();
                    s->fold_stack.pop_back();
                    if (sline < line_no) s->folds[sline] = line_no;
                    s->fold_stack.push_back(line_no);
                }
            }
        }
    }

    s->next_line += chunk_lines;
    s->folds_dirty = true;
    if (out.empty()) return nullptr;
    *out_count = (int)out.size();
    int* res = (int*)malloc(out.size() * sizeof(int));
    if (!res) { *out_count = 0; return nullptr; }
    memcpy(res, out.data(), out.size() * sizeof(int));
    return res;
}

EXPORT const NpLexerState* np_highlight_session_states(void* handle, int* out_count) {
    if (out_count) *out_count = 0;
    if (!handle) return nullptr;
    NpHighlightSession* s = (NpHighlightSession*)handle;
    *out_count = (int)s->line_states.size();
    return s->line_states.empty() ? nullptr : s->line_states.data();
}

EXPORT const int* np_highlight_session_folds(void* handle, int* out_count) {
    if (out_count) *out_count = 0;
    if (!handle) return nullptr;
    NpHighlightSession* s = (NpHighlightSession*)handle;
    if (s->folds_dirty) {
        s->folds_flat.clear();
        s->folds_flat.reserve(s->folds.size() * 2);
        for (const auto& kv : s->folds) {
            s->folds_flat.push_back(kv.first);
            s->folds_flat.push_back(kv.second);
        }
        s->folds_dirty = false;
    }
    *out_count = (int)s->folds_flat.size();
    return s->folds_flat.empty() ? nullptr : s->folds_flat.data();
}

EXPORT void np_highlight_session_destroy(void* handle) {
    if (!handle) return;
    delete (NpHighlightSession*)handle;
}

EXPORT int* np_map_syntax_ranges(const char* text, const int* ranges4, int range_count,
                                 int start_line, int* out_count) {
    if (out_count) *out_count = 0;
    if (!text || !ranges4 || range_count <= 0) return nullptr;
    std::string src(text);
    std::vector<int> idx = build_char_index(src);
    std::vector<int> line_starts;
    line_starts.push_back(0);
    for (size_t b = 0; b < src.size(); b++) {
        if (src[b] == '\n') line_starts.push_back(idx[b + 1]);
    }
    int char_total = idx[src.size()];
    if (start_line < 1) start_line = 1;
    std::vector<int> out;
    out.reserve((size_t)range_count * 5);
    for (int i = 0; i < range_count; i++) {
        int cs = ranges4[i * 4];
        int ce = ranges4[i * 4 + 1];
        int tid = ranges4[i * 4 + 2];
        if (ce <= cs) continue;
        int l1 = 0, c1 = 0, l2 = 0, c2 = 0;
        map_char_pos(cs, char_total, line_starts, l1, c1);
        map_char_pos(ce, char_total, line_starts, l2, c2);
        out.push_back(start_line + l1);
        out.push_back(c1);
        out.push_back(start_line + l2);
        out.push_back(c2);
        out.push_back(tid);
    }
    if (out.empty()) return nullptr;
    *out_count = (int)out.size();
    int* res = (int*)malloc(out.size() * sizeof(int));
    if (!res) { *out_count = 0; return nullptr; }
    memcpy(res, out.data(), out.size() * sizeof(int));
    return res;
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
                c = std::toupper((unsigned char)c); start = false;
            } else if (c == '\n') start = true;
            else if (!std::isspace((unsigned char)c)) start = false;
        }
    } else if (mode == 3) {
        bool new_word = true;
        for (auto& c : s) {
            if (std::isalnum((unsigned char)c)) {
                c = new_word ? std::toupper((unsigned char)c) : std::tolower((unsigned char)c);
                new_word = false;
            } else new_word = true;
        }
    }
    return dup_string(s, out_len);
}

EXPORT char* np_add_line_numbers(const char* text, int start_num, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::string s(text), res;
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
    return dup_string(res, out_len);
}

EXPORT char* np_remove_line_numbers(const char* text, int* out_len) {
    *out_len = 0;
    if (!text) return nullptr;
    std::string s(text), res;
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
    return dup_string(res, out_len);
}

EXPORT void np_free(void* p) { free(p); }
static std::u32string np_utf8_to_u32(const std::string& s) {
    std::u32string out;
    out.reserve(s.size());
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        uint32_t cp = 0;
        int extra = 0;
        if (c < 0x80) { cp = c; extra = 0; }
        else if ((c & 0xE0) == 0xC0) { cp = c & 0x1F; extra = 1; }
        else if ((c & 0xF0) == 0xE0) { cp = c & 0x0F; extra = 2; }
        else if ((c & 0xF8) == 0xF0) { cp = c & 0x07; extra = 3; }
        else { out.push_back(0xFFFD); i++; continue; }
        if (i + extra >= n) { out.push_back(0xFFFD); break; }
        bool ok = true;
        for (int k = 1; k <= extra; k++) {
            unsigned char cc = (unsigned char)s[i + k];
            if ((cc & 0xC0) != 0x80) { ok = false; break; }
            cp = (cp << 6) | (cc & 0x3F);
        }
        if (!ok) { out.push_back(0xFFFD); i++; continue; }
        if (cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) cp = 0xFFFD;
        out.push_back(cp);
        i += 1 + extra;
    }
    return out;
}

static std::string np_u32_to_utf8(const std::u32string& s) {
    std::string out;
    out.reserve(s.size() * 2);
    for (uint32_t cp : s) {
        if (cp < 0x80) {
            out.push_back((char)cp);
        } else if (cp < 0x800) {
            out.push_back((char)(0xC0 | (cp >> 6)));
            out.push_back((char)(0x80 | (cp & 0x3F)));
        } else if (cp < 0x10000) {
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
    return out;
}

static size_t np_utf8_char_count(const std::string& s) {
    size_t count = 0, i = 0, n = s.size();
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        size_t len = 1;
        if (c < 0x80) len = 1;
        else if ((c & 0xE0) == 0xC0) len = 2;
        else if ((c & 0xF0) == 0xE0) len = 3;
        else if ((c & 0xF8) == 0xF0) len = 4;
        if (i + len > n) len = 1;
        i += len;
        count++;
    }
    return count;
}
struct NpJsonValue {
    enum Type { J_NULL, J_BOOL, J_NUM, J_STR, J_ARR, J_OBJ } type = J_NULL;
    bool b = false;
    bool is_int = false;
    long long i64 = 0;
    double num = 0;
    std::string str;
    std::vector<NpJsonValue> arr;
    std::unordered_map<std::string, NpJsonValue> obj;
    std::vector<std::string> keys;
};

static void np_json_skip_ws(const std::string& s, size_t& i) {
    while (i < s.size() && (s[i]==' '||s[i]=='\t'||s[i]=='\r'||s[i]=='\n')) i++;
}

static bool np_json_parse_value(const std::string& s, size_t& i, NpJsonValue& out);

static bool np_json_parse_string(const std::string& s, size_t& i, std::string& out) {
    if (i >= s.size() || s[i] != '"') return false;
    i++;
    out.clear();
    while (i < s.size()) {
        char c = s[i++];
        if (c == '"') return true;
        if (c == '\\') {
            if (i >= s.size()) return false;
            char e = s[i++];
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
                    if (i + 4 > s.size()) return false;
                    std::string hex = s.substr(i, 4);
                    i += 4;
                    uint32_t cp = (uint32_t)strtoul(hex.c_str(), nullptr, 16);
                    if (cp >= 0xD800 && cp <= 0xDBFF &&
                        i + 6 <= s.size() && s[i]=='\\' && s[i+1]=='u') {
                        std::string hex2 = s.substr(i + 2, 4);
                        uint32_t cp2 = (uint32_t)strtoul(hex2.c_str(), nullptr, 16);
                        if (cp2 >= 0xDC00 && cp2 <= 0xDFFF) {
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (cp2 - 0xDC00);
                            i += 6;
                        }
                    }
                    if (cp < 0x80) out.push_back((char)cp);
                    else if (cp < 0x800) {
                        out.push_back((char)(0xC0 | (cp >> 6)));
                        out.push_back((char)(0x80 | (cp & 0x3F)));
                    } else if (cp < 0x10000) {
                        out.push_back((char)(0xE0 | (cp >> 12)));
                        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
                        out.push_back((char)(0x80 | (cp & 0x3F)));
                    } else {
                        out.push_back((char)(0xF0 | (cp >> 18)));
                        out.push_back((char)(0x80 | ((cp >> 12) & 0x3F)));
                        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
                        out.push_back((char)(0x80 | (cp & 0x3F)));
                    }
                    break;
                }
                default: out.push_back(e); break;
            }
        } else {
            out.push_back(c);
        }
    }
    return false;
}

static bool np_json_parse_value(const std::string& s, size_t& i, NpJsonValue& out) {
    np_json_skip_ws(s, i);
    if (i >= s.size()) return false;
    char c = s[i];
    if (c == '"') {
        out.type = NpJsonValue::J_STR;
        return np_json_parse_string(s, i, out.str);
    }
    if (c == '[') {
        out.type = NpJsonValue::J_ARR;
        i++;
        np_json_skip_ws(s, i);
        if (i < s.size() && s[i] == ']') { i++; return true; }
        while (i < s.size()) {
            NpJsonValue v;
            if (!np_json_parse_value(s, i, v)) return false;
            out.arr.push_back(std::move(v));
            np_json_skip_ws(s, i);
            if (i < s.size() && s[i] == ',') { i++; continue; }
            if (i < s.size() && s[i] == ']') { i++; return true; }
            return false;
        }
        return false;
    }
    if (c == '{') {
        out.type = NpJsonValue::J_OBJ;
        i++;
        np_json_skip_ws(s, i);
        if (i < s.size() && s[i] == '}') { i++; return true; }
        while (i < s.size()) {
            std::string key;
            np_json_skip_ws(s, i);
            if (!np_json_parse_string(s, i, key)) return false;
            np_json_skip_ws(s, i);
            if (i >= s.size() || s[i] != ':') return false;
            i++;
            NpJsonValue v;
            if (!np_json_parse_value(s, i, v)) return false;
            if (!out.obj.count(key)) out.keys.push_back(key);
            out.obj[key] = std::move(v);
            np_json_skip_ws(s, i);
            if (i < s.size() && s[i] == ',') { i++; continue; }
            if (i < s.size() && s[i] == '}') { i++; return true; }
            return false;
        }
        return false;
    }
    if (c == 't' && s.compare(i, 4, "true") == 0) {
        out.type = NpJsonValue::J_BOOL; out.b = true; i += 4; return true;
    }
    if (c == 'f' && s.compare(i, 5, "false") == 0) {
        out.type = NpJsonValue::J_BOOL; out.b = false; i += 5; return true;
    }
    if (c == 'n' && s.compare(i, 4, "null") == 0) {
        out.type = NpJsonValue::J_NULL; i += 4; return true;
    }
    if (c == '-' || (c >= '0' && c <= '9')) {
        size_t start = i;
        if (s[i] == '-') i++;
        bool frac = false;
        while (i < s.size() && isdigit((unsigned char)s[i])) i++;
        if (i < s.size() && s[i] == '.') { frac = true; i++; while (i < s.size() && isdigit((unsigned char)s[i])) i++; }
        if (i < s.size() && (s[i]=='e'||s[i]=='E')) {
            frac = true;
            i++;
            if (i < s.size() && (s[i]=='+'||s[i]=='-')) i++;
            while (i < s.size() && isdigit((unsigned char)s[i])) i++;
        }
        out.type = NpJsonValue::J_NUM;
        std::string tok = s.substr(start, i - start);
        out.num = strtod(tok.c_str(), nullptr);
        if (!frac) {
            out.is_int = true;
            try { out.i64 = std::stoll(tok); } catch (...) { out.is_int = false; }
        }
        return true;
    }
    return false;
}

static void np_json_escape(const std::string& s, std::string& out) {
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
                    snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else out.push_back((char)c);
        }
    }
}
static void np_udl_split_words(const std::string& raw, bool split_commas, std::vector<std::string>& out) {
    std::string cur;
    for (char ch : raw) {
        bool sep = (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n' || (split_commas && ch == ','));
        if (sep) {
            if (!cur.empty()) { out.push_back(cur); cur.clear(); }
        } else cur.push_back(ch);
    }
    if (!cur.empty()) out.push_back(cur);
}
static void np_udl_json_words(const NpJsonValue& v, std::vector<std::string>& out, bool split_commas) {
    if (v.type == NpJsonValue::J_STR) {
        np_udl_split_words(v.str, split_commas, out);
    } else if (v.type == NpJsonValue::J_ARR) {
        for (const auto& item : v.arr) {
            if (item.type == NpJsonValue::J_STR) np_udl_split_words(item.str, split_commas, out);
        }
    }
}
static bool np_udl_json_bool(const std::unordered_map<std::string, NpJsonValue>& obj,
                             const char* key, bool defval) {
    auto it = obj.find(key);
    if (it == obj.end()) return defval;
    const NpJsonValue& v = it->second;
    if (v.type == NpJsonValue::J_BOOL) return v.b;
    if (v.type == NpJsonValue::J_NUM) return v.num != 0.0;
    if (v.type == NpJsonValue::J_STR) {
        std::string s = np_to_lower(np_udl_trim(v.str));
        return s == "true" || s == "1" || s == "yes" || s == "on";
    }
    return defval;
}
static std::string np_udl_json_str(const std::unordered_map<std::string, NpJsonValue>& obj,
                                   const char* key, const std::string& defval = "") {
    auto it = obj.find(key);
    if (it == obj.end() || it->second.type != NpJsonValue::J_STR) return defval;
    return it->second.str;
}
static void np_udl_dedupe_keep(std::vector<std::string>& v) {
    std::vector<std::string> out;
    std::unordered_set<std::string> seen;
    for (const auto& s : v) {
        if (s.empty()) continue;
        if (seen.insert(s).second) out.push_back(s);
    }
    v.swap(out);
}
EXPORT void np_udl_clear() {
    g_udl_defs.clear();
    g_udl_by_name.clear();
}
EXPORT int np_udl_register(const char* json) {
    if (!json || !*json) return 0;
    std::string src(json);
    size_t i = 0;
    np_json_skip_ws(src, i);
    NpJsonValue root;
    if (!np_json_parse_value(src, i, root) || root.type != NpJsonValue::J_OBJ) return 0;
    np_json_skip_ws(src, i);
    if (i != src.size()) return 0;
    const auto& obj = root.obj;
    auto it_name = obj.find("name");
    if (it_name == obj.end() || it_name->second.type != NpJsonValue::J_STR) return 0;
    std::string name = np_udl_trim(it_name->second.str);
    if (name.empty()) return 0;
    NpUdlDef def;
    def.name = name;
    def.display = "UDL: " + name;
    def.case_sensitive = np_udl_json_bool(obj, "case_sensitive", false);
    auto it_ext = obj.find("extensions");
    if (it_ext == obj.end()) it_ext = obj.find("ext");
    std::vector<std::string> exts;
    if (it_ext != obj.end()) np_udl_json_words(it_ext->second, exts, true);
    for (const auto& raw : exts) {
        std::string e = np_to_lower(np_udl_trim(raw));
        while (!e.empty() && (e[0] == '.' || e[0] == '*')) e.erase(0, 1);
        if (!e.empty()) def.extensions.push_back(e);
    }
    np_udl_dedupe_keep(def.extensions);
    auto load_words = [&](const char* key, std::vector<std::string>& words,
                          std::unordered_set<std::string>& lookup) {
        auto it = obj.find(key);
        if (it == obj.end()) return;
        std::vector<std::string> raw;
        np_udl_json_words(it->second, raw, true);
        for (const auto& w : raw) {
            if (w.empty()) continue;
            words.push_back(w);
            lookup.insert(def.case_sensitive ? w : np_to_lower(w));
        }
    };
    load_words("keywords", def.keyword_words, def.keywords_lookup);
    load_words("types", def.type_words, def.types_lookup);
    load_words("builtins", def.builtin_words, def.builtins_lookup);
    std::vector<std::string> lcs;
    auto it_lc = obj.find("line_comments");
    if (it_lc != obj.end()) np_udl_json_words(it_lc->second, lcs, false);
    else {
        auto it_lc2 = obj.find("line_comment");
        if (it_lc2 != obj.end()) np_udl_json_words(it_lc2->second, lcs, false);
    }
    for (const auto& s : lcs) {
        std::string t = np_udl_trim(s);
        if (!t.empty()) def.line_comments.push_back(t);
    }
    np_udl_dedupe_keep(def.line_comments);
    def.block_start = np_udl_trim(np_udl_json_str(obj, "block_comment_start", ""));
    def.block_end = np_udl_trim(np_udl_json_str(obj, "block_comment_end", ""));
    if (def.block_start.empty() || def.block_end.empty()) {
        def.block_start.clear();
        def.block_end.clear();
    }
    std::vector<std::string> delims;
    auto it_sd = obj.find("string_delimiters");
    if (it_sd != obj.end()) np_udl_json_words(it_sd->second, delims, false);
    else {
        auto it_sd2 = obj.find("string_delimiter");
        if (it_sd2 != obj.end()) np_udl_json_words(it_sd2->second, delims, false);
    }
    for (const auto& s : delims) if (!s.empty()) def.string_delimiters.push_back(s);
    np_udl_dedupe_keep(def.string_delimiters);
    def.escape_char = np_udl_json_str(obj, "escape_char", "\\");
    def.highlight_numbers = np_udl_json_bool(obj, "numbers", true);
    def.multiline_strings = np_udl_json_bool(obj, "multiline_strings", false);
    def.fold_brackets = np_udl_json_bool(obj, "fold_brackets", true);
    std::string low_name = np_to_lower(name);
    auto existing = g_udl_by_name.find(low_name);
    if (existing != g_udl_by_name.end()) {
        size_t idx = (size_t)existing->second;
        def.id = g_udl_defs[idx].id;
        g_udl_defs[idx] = def;
        return def.id;
    }
    def.id = (int)g_udl_defs.size() + 1;
    g_udl_defs.push_back(def);
    g_udl_by_name[low_name] = (int)g_udl_defs.size() - 1;
    return def.id;
}

struct NpMacroOp {
    int type;
    std::string index;
    std::string start;
    std::string end;
    std::string text;
};

struct NpMacroRecorder {
    bool recording = false;
    std::vector<NpMacroOp> ops;
};

static std::string np_macro_ops_to_json(const std::vector<NpMacroOp>& ops) {
    std::string out = "{\"version\":1,\"ops\":[";
    for (size_t i = 0; i < ops.size(); i++) {
        if (i) out += ",";
        const auto& op = ops[i];
        out += "{\"type\":\"";
        switch (op.type) {
            case 0: out += "insert"; break;
            case 1: out += "delete"; break;
            case 2: out += "replace"; break;
            case 3: out += "set_cursor"; break;
            default: out += "select"; break;
        }
        out += "\"";
        if (!op.index.empty()) { out += ",\"index\":\""; np_json_escape(op.index, out); out += "\""; }
        if (!op.start.empty()) { out += ",\"start\":\""; np_json_escape(op.start, out); out += "\""; }
        if (!op.end.empty()) { out += ",\"end\":\""; np_json_escape(op.end, out); out += "\""; }
        if (!op.text.empty()) { out += ",\"text\":\""; np_json_escape(op.text, out); out += "\""; }
        out += "}";
    }
    out += "]}";
    return out;
}

static std::vector<NpMacroOp> np_macro_ops_from_json(const std::string& json, bool* ok = nullptr) {
    std::vector<NpMacroOp> ops;
    if (ok) *ok = false;
    NpJsonValue root;
    size_t i = 0;
    while (i < json.size() && (json[i] == ' ' || json[i] == '\t' || json[i] == '\n' || json[i] == '\r')) i++;
    if (!np_json_parse_value(json, i, root) || root.type != NpJsonValue::J_OBJ) return ops;
    while (i < json.size() && (json[i] == ' ' || json[i] == '\t' || json[i] == '\n' || json[i] == '\r')) i++;
    if (i != json.size()) return ops;
    auto it_ops = root.obj.find("ops");
    if (it_ops == root.obj.end() || it_ops->second.type != NpJsonValue::J_ARR) return ops;
    if (ok) *ok = true;
    for (const auto& item : it_ops->second.arr) {
        if (item.type != NpJsonValue::J_OBJ) continue;
        auto get_str = [&](const char* key) -> std::string {
            auto it = item.obj.find(key);
            if (it != item.obj.end() && it->second.type == NpJsonValue::J_STR) return it->second.str;
            return "";
        };
        NpMacroOp op{};
        std::string t = get_str("type");
        if (t == "insert") op.type = 0;
        else if (t == "delete") op.type = 1;
        else if (t == "replace") op.type = 2;
        else if (t == "set_cursor") op.type = 3;
        else if (t == "select") op.type = 4;
        else continue;
        op.index = get_str("index");
        op.start = get_str("start");
        op.end = get_str("end");
        op.text = get_str("text");
        ops.push_back(std::move(op));
    }
    return ops;
}

static void np_macro_compress_ops(std::vector<NpMacroOp>& ops) {
    std::vector<NpMacroOp> out;
    out.reserve(ops.size());
    auto parse_base = [](const std::string& s) -> long long {
        if (s.rfind("1.0+", 0) == 0 && !s.empty() && s.back() == 'c') {
            try { return std::stoll(s.substr(4, s.size() - 5)); } catch (...) { return -1; }
        }
        return -1;
    };
    for (auto& op : ops) {
        if (op.type == 0) {
            if (op.text.empty()) continue;
        } else if (op.type == 1) {
            if (op.start.empty() || op.end.empty() || op.start == op.end) continue;
        } else if (op.type == 2) {
            if (op.start.empty() || op.end.empty() ||
                (op.start == op.end && op.text.empty())) continue;
        } else if (op.type == 3) {
            if (op.index.empty()) continue;
            if (!out.empty() && out.back().type == 3 && out.back().index == op.index) continue;
        } else if (op.type == 4) {
            if (op.start.empty() || op.end.empty() || op.start == op.end) continue;
            if (!out.empty() && out.back().type == 4 &&
                out.back().start == op.start && out.back().end == op.end) continue;
        }
        if (op.type == 0 && !out.empty() && out.back().type == 0) {
            long long p1 = parse_base(out.back().index);
            long long p2 = parse_base(op.index);
            if (p1 >= 0 && p2 >= 0 &&
                p1 + (long long)np_utf8_char_count(out.back().text) == p2) {
                out.back().text += op.text;
                continue;
            }
        }
        out.push_back(op);
    }
    ops = std::move(out);
}

static std::vector<size_t> np_build_line_starts_u32(const std::u32string& text) {
    std::vector<size_t> starts;
    starts.push_back(0);
    for (size_t i = 0; i < text.size(); i++) {
        if (text[i] == '\n') starts.push_back(i + 1);
    }
    return starts;
}

static size_t np_parse_tk_index(const std::string& idx, const std::u32string& text,
                                const std::vector<size_t>& line_starts) {
    if (idx.empty()) return text.size();
    if (idx.rfind("1.0+", 0) == 0) {
        std::string rest = idx.substr(4);
        if (!rest.empty() && rest.back() == 'c') rest.pop_back();
        try { return (size_t)std::stoll(rest); } catch (...) { return 0; }
    }
    if (idx == "1.0") return 0;
    if (idx == "end") return text.size();
    if (idx == "end-1c") return text.size() > 0 ? text.size() - 1 : 0;
    size_t dot = idx.find('.');
    if (dot != std::string::npos) {
        try {
            int row = std::stoi(idx.substr(0, dot));
            int col = std::stoi(idx.substr(dot + 1));
            if (row < 1) row = 1;
            if ((size_t)(row - 1) >= line_starts.size()) return text.size();
            size_t start = line_starts[row - 1];
            size_t next_start = (row < (int)line_starts.size()) ? line_starts[row] : text.size();
            size_t line_len = next_start - start;
            if (next_start > start && text[next_start - 1] == '\n') line_len--;
            if (col < 0) col = 0;
            if ((size_t)col > line_len) col = (int)line_len;
            return start + col;
        } catch (...) { return 0; }
    }
    return 0;
}

static size_t np_parse_tk_index_auto(const std::string& idx, const std::u32string& text) {
    if (idx.rfind("1.0+", 0) == 0 || idx == "1.0" ||
        idx == "end" || idx == "end-1c") {
        std::vector<size_t> dummy;
        return np_parse_tk_index(idx, text, dummy);
    }
    auto line_starts = np_build_line_starts_u32(text);
    return np_parse_tk_index(idx, text, line_starts);
}

struct NpMacroPlayResult {
    std::u32string text;
    size_t cursor = 0;
    bool has_sel = false;
    size_t sel_start = 0;
    size_t sel_end = 0;
};

static NpMacroPlayResult np_macro_apply_ops(const std::u32string& initial_text,
                                           const std::vector<NpMacroOp>& ops,
                                           int repeat_count) {
    NpMacroPlayResult res;
    res.text = initial_text;
    res.cursor = 0;
    for (int rep = 0; rep < repeat_count; rep++) {
        for (const auto& op : ops) {
            if (op.type == 0) {
                size_t pos = np_parse_tk_index_auto(op.index, res.text);
                std::u32string ins = np_utf8_to_u32(op.text);
                if (pos > res.text.size()) pos = res.text.size();
                res.text.insert(pos, ins);
                res.cursor = pos + ins.size();
            } else if (op.type == 1) {
                size_t s = np_parse_tk_index_auto(op.start, res.text);
                size_t e = np_parse_tk_index_auto(op.end, res.text);
                if (s > res.text.size()) s = res.text.size();
                if (e > res.text.size()) e = res.text.size();
                if (s > e) std::swap(s, e);
                res.text.erase(s, e - s);
                res.cursor = s;
            } else if (op.type == 2) {
                size_t s = np_parse_tk_index_auto(op.start, res.text);
                size_t e = np_parse_tk_index_auto(op.end, res.text);
                if (s > res.text.size()) s = res.text.size();
                if (e > res.text.size()) e = res.text.size();
                if (s > e) std::swap(s, e);
                std::u32string ins = np_utf8_to_u32(op.text);
                res.text.replace(s, e - s, ins);
                res.cursor = s + ins.size();
            } else if (op.type == 3) {
                size_t pos = np_parse_tk_index_auto(op.index, res.text);
                if (pos > res.text.size()) pos = res.text.size();
                res.cursor = pos;
                res.has_sel = false;
            } else if (op.type == 4) {
                size_t s = np_parse_tk_index_auto(op.start, res.text);
                size_t e = np_parse_tk_index_auto(op.end, res.text);
                if (s > res.text.size()) s = res.text.size();
                if (e > res.text.size()) e = res.text.size();
                if (s > e) std::swap(s, e);
                res.has_sel = true;
                res.sel_start = s;
                res.sel_end = e;
                res.cursor = e;
            }
        }
    }
    return res;
}

EXPORT void* np_macro_create() {
    return new NpMacroRecorder();
}

EXPORT void np_macro_destroy(void* handle) {
    delete (NpMacroRecorder*)handle;
}

EXPORT void np_macro_start(void* handle) {
    if (!handle) return;
    auto* rec = (NpMacroRecorder*)handle;
    rec->recording = true;
    rec->ops.clear();
}

EXPORT void np_macro_stop(void* handle) {
    if (!handle) return;
    auto* rec = (NpMacroRecorder*)handle;
    if (!rec->recording) return;
    rec->recording = false;
    np_macro_compress_ops(rec->ops);
}

EXPORT int np_macro_is_recording(void* handle) {
    if (!handle) return 0;
    return ((NpMacroRecorder*)handle)->recording ? 1 : 0;
}

EXPORT void np_macro_record_op(void* handle, const char* type, const char* index,
                               const char* start, const char* end, const char* text) {
    if (!handle || !type) return;
    auto* rec = (NpMacroRecorder*)handle;
    if (!rec->recording) return;
    NpMacroOp op{};
    if (strcmp(type, "insert") == 0) op.type = 0;
    else if (strcmp(type, "delete") == 0) op.type = 1;
    else if (strcmp(type, "replace") == 0) op.type = 2;
    else if (strcmp(type, "set_cursor") == 0) op.type = 3;
    else if (strcmp(type, "select") == 0) op.type = 4;
    else return;
    if (index) op.index = index;
    if (start) op.start = start;
    if (end) op.end = end;
    if (text) op.text = text;
    rec->ops.push_back(std::move(op));
}

EXPORT void np_macro_compress(void* handle) {
    if (!handle) return;
    auto* rec = (NpMacroRecorder*)handle;
    np_macro_compress_ops(rec->ops);
}

EXPORT int np_macro_op_count(void* handle) {
    if (!handle) return 0;
    return (int)((NpMacroRecorder*)handle)->ops.size();
}

EXPORT char* np_macro_to_json(void* handle, int* out_len) {
    if (out_len) *out_len = 0;
    if (!handle) return nullptr;
    auto* rec = (NpMacroRecorder*)handle;
    std::string json = np_macro_ops_to_json(rec->ops);
    char* r = (char*)malloc(json.size() + 1);
    if (!r) return nullptr;
    memcpy(r, json.data(), json.size());
    r[json.size()] = '\0';
    if (out_len) *out_len = (int)json.size();
    return r;
}

EXPORT int np_macro_from_json(void* handle, const char* json) {
    if (!handle || !json) return 0;
    auto* rec = (NpMacroRecorder*)handle;
    bool ok = false;
    std::vector<NpMacroOp> ops = np_macro_ops_from_json(json, &ok);
    if (!ok) {
        rec->ops.clear();
        return 0;
    }
    rec->ops = std::move(ops);
    np_macro_compress_ops(rec->ops);
    return 1;
}

EXPORT char* np_macro_play(void* handle, const char* text, int repeat_count,
                           int* out_len, int* out_cursor,
                           int* out_sel_start, int* out_sel_end, int* out_has_sel) {
    if (out_len) *out_len = 0;
    if (out_cursor) *out_cursor = 0;
    if (out_sel_start) *out_sel_start = 0;
    if (out_sel_end) *out_sel_end = 0;
    if (out_has_sel) *out_has_sel = 0;
    if (!handle || !text) return nullptr;
    auto* rec = (NpMacroRecorder*)handle;
    if (rec->ops.empty()) return nullptr;
    if (repeat_count < 1) repeat_count = 1;

    std::u32string initial = np_utf8_to_u32(text);
    NpMacroPlayResult res = np_macro_apply_ops(initial, rec->ops, repeat_count);
    std::string utf8 = np_u32_to_utf8(res.text);
    char* r = (char*)malloc(utf8.size() + 1);
    if (!r) return nullptr;
    memcpy(r, utf8.data(), utf8.size());
    r[utf8.size()] = '\0';
    if (out_len) *out_len = (int)utf8.size();
    if (out_cursor) *out_cursor = (int)res.cursor;
    if (out_sel_start) *out_sel_start = (int)res.sel_start;
    if (out_sel_end) *out_sel_end = (int)res.sel_end;
    if (out_has_sel) *out_has_sel = res.has_sel ? 1 : 0;
    return r;
}

static const std::unordered_set<std::string_view>& np_kw_php() {
    static const std::unordered_set<std::string_view> s = {
        "abstract","and","array","as","break","callable","case","catch","class","clone",
        "const","continue","declare","default","die","do","echo","else","elseif","empty",
        "enddeclare","endfor","endforeach","endif","endswitch","endwhile","extends","final",
        "finally","fn","for","foreach","function","global","goto","if","implements","include",
        "include_once","instanceof","insteadof","interface","isset","list","match","namespace",
        "new","or","print","private","protected","public","readonly","require","require_once",
        "return","static","switch","throw","trait","try","unset","use","var","while","xor",
        "yield","true","false","null","int","float","string","bool","void","iterable","object"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_ruby() {
    static const std::unordered_set<std::string_view> s = {
        "BEGIN","END","alias","and","begin","break","case","class","def","defined?","do",
        "else","elsif","end","ensure","false","for","if","in","module","next","nil","not",
        "or","redo","rescue","retry","return","self","super","then","true","undef","unless",
        "until","when","while","yield","require","include","extend","attr_accessor",
        "attr_reader","attr_writer","puts","print","p","raise","lambda","proc"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_lua() {
    static const std::unordered_set<std::string_view> s = {
        "and","break","do","else","elseif","end","false","for","function","goto","if","in",
        "local","nil","not","or","repeat","return","then","true","until","while","print",
        "pairs","ipairs","table","string","math","io","os","require","setmetatable","getmetatable"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_r() {
    static const std::unordered_set<std::string_view> s = {
        "if","else","repeat","while","function","for","next","break","TRUE","FALSE","NULL",
        "Inf","NaN","NA","NA_integer_","NA_real_","NA_complex_","NA_character_","in","library",
        "require","return","c","list","data.frame","matrix","vector","factor","print","paste",
        "length","names","class","typeof","mean","median","sum","min","max","which","seq"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_css() {
    static const std::unordered_set<std::string_view> s = {
        "color","background","background-color","background-image","margin","margin-top",
        "margin-right","margin-bottom","margin-left","padding","padding-top","padding-right",
        "padding-bottom","padding-left","border","border-radius","border-color","border-width",
        "border-style","display","position","top","right","bottom","left","width","height",
        "min-width","min-height","max-width","max-height","font","font-family","font-size",
        "font-weight","font-style","line-height","text-align","text-decoration","text-transform",
        "letter-spacing","vertical-align","white-space","overflow","overflow-x","overflow-y",
        "opacity","visibility","z-index","float","clear","flex","flex-direction","flex-wrap",
        "justify-content","align-items","align-content","align-self","gap","row-gap","column-gap",
        "grid","grid-template-columns","grid-template-rows","grid-column","grid-row","transition",
        "transform","animation","box-shadow","box-sizing","cursor","content","outline","none",
        "block","inline","inline-block","relative","absolute","fixed","sticky","center","bold",
        "solid","dashed","hidden","auto","pointer","inherit","initial","unset","important"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_html() {
    static const std::unordered_set<std::string_view> s = {
        "html","head","body","title","meta","link","script","style","div","span","a","img","p",
        "h1","h2","h3","h4","h5","h6","ul","ol","li","table","thead","tbody","tr","td","th",
        "form","input","button","select","option","textarea","label","header","footer","nav",
        "section","article","aside","main","canvas","svg","video","audio","iframe","br","hr",
        "class","id","href","src","alt","type","value","name","placeholder","rel","target",
        "width","height","disabled","checked","selected","readonly","required","doctype"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_docker() {
    static const std::unordered_set<std::string_view> s = {
        "FROM","RUN","CMD","LABEL","MAINTAINER","EXPOSE","ENV","ADD","COPY","ENTRYPOINT",
        "VOLUME","USER","WORKDIR","ARG","ONBUILD","STOPSIGNAL","HEALTHCHECK","SHELL","AS",
        "from","run","cmd","label","maintainer","expose","env","add","copy","entrypoint",
        "volume","user","workdir","arg","onbuild","stopsignal","healthcheck","shell","as"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_make() {
    static const std::unordered_set<std::string_view> s = {
        "define","endef","undefine","ifdef","ifndef","ifeq","ifneq","else","endif",
        "include","sinclude","-include","override","export","unexport","private","vpath",
        ".PHONY",".SUFFIXES",".DEFAULT",".PRECIOUS",".INTERMEDIATE",".SECONDARY",
        ".SECONDEXPANSION",".DELETE_ON_ERROR",".IGNORE",".LOW_RESOLUTION_TIME",
        ".SILENT",".EXPORT_ALL_VARIABLES",".NOTPARALLEL",".ONESHELL",".POSIX",
        "wildcard","patsubst","subst","strip","findstring","filter","filter-out","sort",
        "word","wordlist","words","firstword","lastword","dir","notdir","suffix",
        "basename","addsuffix","addprefix","join","realpath","abspath","if","or","and",
        "foreach","file","call","value","eval","origin","flavor","shell","error","warning",
        "info","let","intcmp","guile","make","MAKEFLAGS","MAKEFILE_LIST","CURDIR","SHELL",
        "CC","CXX","CFLAGS","CXXFLAGS","CPPFLAGS","LDFLAGS","LDLIBS","AR","RM","AS","LD",
        "DEFAULT_GOAL","VPATH","prefix","bindir","includedir"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_cmake() {
    static const std::unordered_set<std::string_view> s = {
        "cmake_minimum_required","project","add_executable","add_library","add_subdirectory",
        "add_custom_command","add_custom_target","add_definitions","add_compile_options",
        "add_compile_definitions","add_test","add_dependencies","add_link_options",
        "target_link_libraries","target_link_options","target_include_directories",
        "target_compile_options","target_compile_definitions","target_compile_features",
        "target_sources","target_precompile_headers","set","unset","option","if","elseif",
        "else","endif","foreach","endforeach","while","endwhile","function","endfunction",
        "macro","endmacro","include","find_package","find_library","find_path","find_program",
        "find_file","message","install","file","string","list","get_filename_component",
        "configure_file","return","break","continue","math","set_property","get_property",
        "set_target_properties","get_target_property","set_directory_properties",
        "get_directory_property","set_source_files_properties","get_source_file_property",
        "mark_as_advanced","execute_process","configure_package_config_file",
        "write_basic_package_version_file","include_directories","link_directories",
        "link_libraries","enable_testing","enable_language","enable_language_features",
        "cmake_parse_arguments","cmake_policy","cmake_host_system_information",
        "remove_definitions","aux_source_directory","block","endblock","separate_arguments",
        "set_tests_properties","ctest_test","build_command",
        "include_guard","define_property","variable_watch","site_name"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_literal() {
    static const std::unordered_set<std::string_view> s = { "true","false","null" };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_perl() {
    static const std::unordered_set<std::string_view> s = {
        "sub","my","our","state","local","use","no","require","package","BEGIN","END",
        "CHECK","INIT","UNITCHECK","if","elsif","else","unless","while","until","for",
        "foreach","continue","last","next","redo","goto","return","given","when","default",
        "do","eval","die","warn","print","printf","say","open","close","read","write",
        "binmode","opendir","readdir","closedir","mkdir","rmdir","unlink","rename",
        "chomp","chop","chr","ord","lc","uc","lcfirst","ucfirst","length","substr","index",
        "rindex","sprintf","sort","reverse","grep","map","push","pop","shift","unshift",
        "splice","split","join","keys","values","each","exists","delete","defined","undef",
        "ref","bless","scalar","wantarray","caller","exit","sleep","time","times",
        "localtime","gmtime","stat","lstat","chdir","glob","system","exec","fork","wait",
        "kill","pipe","select","tie","untie","tied","reset","prototype","b","eq","ne",
        "lt","gt","le","ge","cmp","and","or","not","xor","x"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_builtin_perl() {
    static const std::unordered_set<std::string_view> s = {
        "STDIN","STDOUT","STDERR","ARGV","ENV","INC","__PACKAGE__","__FILE__","__LINE__",
        "print","printf","say","sprintf","chomp","chop","join","split","map","grep",
        "keys","values","push","pop","shift","unshift","sort","reverse","length","substr"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_swift() {
    static const std::unordered_set<std::string_view> s = {
        "associatedtype","class","deinit","enum","extension","fileprivate","func","import",
        "init","inout","internal","let","open","operator","private","precedencegroup",
        "protocol","public","rethrows","static","struct","subscript","typealias","var",
        "break","case","catch","continue","default","defer","do","else","fallthrough",
        "for","guard","if","in","repeat","return","throw","switch","where","while",
        "as","Any","false","is","nil","self","Self","super","throws","true","try",
        "async","await","actor","nonisolated","some","any","mutating","nonmutating",
        "convenience","required","override","final","lazy","weak","unowned","indirect",
        "dynamic","optional","infix","prefix","postfix","left","right","none",
        "Type","Protocol","set","get","willSet","didSet","newValue","oldValue"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_type_swift() {
    static const std::unordered_set<std::string_view> s = {
        "Int","Int8","Int16","Int32","Int64","UInt","UInt8","UInt16","UInt32","UInt64",
        "Float","Double","CGFloat","Bool","String","Character","Substring","Void",
        "Array","Dictionary","Set","Optional","Result","Error","Range","ClosedRange",
        "URL","Data","Date","UUID","Any","AnyObject","AnyHashable","Equatable",
        "Hashable","Comparable","Codable","Encodable","Decodable","Identifiable",
        "Numeric","BinaryInteger","FloatingPoint","Sequence","Collection","Never"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_builtin_swift() {
    static const std::unordered_set<std::string_view> s = {
        "print","debugPrint","dump","abs","min","max","zip","stride","swap","type","fatalError","assert","precondition","readLine"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_verilog() {
    static const std::unordered_set<std::string_view> s = {
        "module","endmodule","macromodule","input","output","inout","wire","reg","logic",
        "bit","byte","shortint","int","longint","integer","time","real","realtime","shortreal",
        "parameter","localparam","defparam","specparam","assign","deassign","force","release",
        "always","always_ff","always_comb","always_latch","initial","final","begin","end",
        "if","else","case","casex","casez","endcase","default","for","while","repeat",
        "forever","do","foreach","function","endfunction","task","endtask","generate",
        "endgenerate","genvar","posedge","negedge","edge","or","and","not","xor","nand",
        "nor","xnor","buf","bufif0","bufif1","notif0","notif1","tri","tri0","tri1","triand",
        "trior","trireg","wand","wor","supply0","supply1","highz0","highz1","strong0",
        "strong1","pull0","pull1","weak0","weak1","signed","unsigned","typedef","struct",
        "enum","union","packed","interface","endinterface","modport","package","endpackage",
        "import","export","class","endclass","extends","implements","virtual","pure","extern",
        "static","automatic","local","protected","const","ref","void","string","event",
        "fork","join","join_any","join_none","wait","disable","specify","endspecify",
        "primitive","endprimitive","table","endtable","assert","assume","cover","property",
        "endproperty","sequence","endsequence","clocking","endclocking","program","endprogram",
        "return","break","continue","unique","unique0","priority","rand","randc","constraint",
        "solve","before","with","inside","dist","null","this","super","new","alias","bind",
        "covergroup","endgroup","coverpoint","cross","bins","illegal_bins","ignore_bins",
        "checker","endchecker","let","type","matches","tagged","chandle","event"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_type_verilog() {
    static const std::unordered_set<std::string_view> s = {
        "logic","bit","byte","shortint","int","longint","integer","time","real","realtime",
        "wire","reg","signed","unsigned","void","string","chandle","event"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_vhdl() {
    static const std::unordered_set<std::string_view> s = {
        "ABS","ACCESS","AFTER","ALIAS","ALL","AND","ARCHITECTURE","ARRAY","ASSERT","ATTRIBUTE",
        "BEGIN","BLOCK","BODY","BUFFER","BUS","CASE","COMPONENT","CONFIGURATION","CONSTANT",
        "DISCONNECT","DOWNTO","ELSE","ELSIF","END","ENTITY","EXIT","FILE","FOR","FUNCTION",
        "GENERATE","GENERIC","GROUP","GUARDED","IF","IMPURE","IN","INERTIAL","INOUT","IS",
        "LABEL","LIBRARY","LINKAGE","LITERAL","LOOP","MAP","MOD","NAND","NEW","NEXT","NOR",
        "NOT","NULL","OF","ON","OPEN","OR","OTHERS","OUT","PACKAGE","PORT","POSTPONED",
        "PROCEDURE","PROCESS","PURE","RANGE","RECORD","REGISTER","REJECT","REM","REPORT",
        "RETURN","ROL","ROR","SELECT","SEVERITY","SHARED","SIGNAL","SLA","SLL","SRA","SRL",
        "SUBTYPE","THEN","TO","TRANSPORT","TYPE","UNAFFECTED","UNITS","UNTIL","USE",
        "VARIABLE","WAIT","WHEN","WHILE","WITH","XNOR","XOR","STD_LOGIC","STD_LOGIC_VECTOR",
        "STD_ULOGIC","STD_ULOGIC_VECTOR","INTEGER","NATURAL","POSITIVE","BOOLEAN","BIT",
        "BIT_VECTOR","STRING","CHARACTER","TIME","REAL","SEVERITY_LEVEL","TRUE","FALSE"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_kw_terraform() {
    static const std::unordered_set<std::string_view> s = {
        "resource","data","provider","variable","output","module","locals","terraform",
        "backend","required_providers","required_version","dynamic","content","for_each",
        "count","depends_on","lifecycle","create_before_destroy","prevent_destroy",
        "ignore_changes","replace_triggered_by","provisioner","connection","for","in",
        "if","else","true","false","null","each","self","path","var","local","source",
        "version","alias","default","description","type","sensitive","nullable",
        "validation","condition","error_message","when","on_failure","endpoint"
    };
    return s;
}
static const std::unordered_set<std::string_view>& np_builtin_terraform() {
    static const std::unordered_set<std::string_view> s = {
        "file","fileexists","filebase64","templatefile","jsonencode","jsondecode",
        "yamlencode","yamldecode","base64encode","base64decode","base64gzip","md5","sha1",
        "sha256","sha512","uuid","timestamp","format","formatlist","join","split","lower",
        "upper","title","trim","trimspace","trimprefix","trimsuffix","replace","regex",
        "regexall","substr","length","index","element","concat","contains","distinct",
        "chunklist","coalesce","compact","flatten","keys","values","lookup","merge","one",
        "range","reverse","setintersection","setsubtract","setunion","slice","sort","sum",
        "tobool","tolist","tomap","tonumber","toset","tostring","try","can","abs","ceil",
        "floor","log","max","min","parseint","pow","signum","chomp","indent","alltrue",
        "anytrue","zipmap","cidrhost","cidrnetmask","cidrsubnet","textencodebase64","textdecodebase64"
    };
    return s;
}

static std::vector<const std::unordered_set<std::string_view>*> np_lang_kw_sets(NpLangId lang) {
    std::vector<const std::unordered_set<std::string_view>*> sets;
    switch (lang) {
        case NP_LANG_CPP: sets.push_back(&np_kw_cpp()); sets.push_back(&np_type_cpp()); break;
        case NP_LANG_PYTHON: sets.push_back(&np_kw_python()); sets.push_back(&np_builtin_python()); break;
        case NP_LANG_JS: sets.push_back(&np_kw_js()); break;
        case NP_LANG_JAVA: sets.push_back(&np_kw_java()); break;
        case NP_LANG_GO: sets.push_back(&np_kw_go()); sets.push_back(&np_type_go()); sets.push_back(&np_builtin_go()); break;
        case NP_LANG_RUST: sets.push_back(&np_kw_rust()); break;
        case NP_LANG_SQL: sets.push_back(&np_kw_sql()); break;
        case NP_LANG_SHELL: sets.push_back(&np_kw_shell()); break;
        case NP_LANG_BATCH: sets.push_back(&np_kw_batch()); break;
        case NP_LANG_PHP: sets.push_back(&np_kw_php()); break;
        case NP_LANG_RUBY: sets.push_back(&np_kw_ruby()); break;
        case NP_LANG_LUA: sets.push_back(&np_kw_lua()); break;
        case NP_LANG_R: sets.push_back(&np_kw_r()); break;
        case NP_LANG_CSS: sets.push_back(&np_kw_css()); break;
        case NP_LANG_HTML: sets.push_back(&np_kw_html()); break;
        case NP_LANG_JSON:
        case NP_LANG_YAML:
        case NP_LANG_TOML:
        case NP_LANG_INI: sets.push_back(&np_kw_literal()); break;
        case NP_LANG_DOCKER: sets.push_back(&np_kw_docker()); break;
        case NP_LANG_MAKE: sets.push_back(&np_kw_make()); break;
        case NP_LANG_CMAKE: sets.push_back(&np_kw_cmake()); break;
        case NP_LANG_PERL: sets.push_back(&np_kw_perl()); sets.push_back(&np_builtin_perl()); break;
        case NP_LANG_VERILOG: sets.push_back(&np_kw_verilog()); sets.push_back(&np_type_verilog()); break;
        case NP_LANG_VHDL: sets.push_back(&np_kw_vhdl()); break;
        case NP_LANG_SWIFT: sets.push_back(&np_kw_swift()); sets.push_back(&np_type_swift()); sets.push_back(&np_builtin_swift()); break;
        case NP_LANG_TERRAFORM: sets.push_back(&np_kw_terraform()); sets.push_back(&np_builtin_terraform()); break;
        default: break;
    }
    return sets;
}

static size_t np_char_to_byte(const std::string& s, int char_pos) {
    if (char_pos <= 0) return 0;
    size_t b = 0;
    int cc = 0;
    while (b < s.size() && cc < char_pos) {
        unsigned char c = (unsigned char)s[b];
        size_t n = 1;
        if ((c & 0x80) == 0) n = 1;
        else if ((c & 0xE0) == 0xC0) n = 2;
        else if ((c & 0xF0) == 0xE0) n = 3;
        else if ((c & 0xF8) == 0xF0) n = 4;
        if (b + n > s.size()) n = 1;
        b += n;
        cc++;
    }
    return b;
}

static int np_byte_to_char(const std::string& s, size_t byte_pos) {
    int cc = 0;
    size_t b = 0;
    while (b < byte_pos && b < s.size()) {
        unsigned char c = (unsigned char)s[b];
        size_t n = 1;
        if ((c & 0x80) == 0) n = 1;
        else if ((c & 0xE0) == 0xC0) n = 2;
        else if ((c & 0xF0) == 0xE0) n = 3;
        else if ((c & 0xF8) == 0xF0) n = 4;
        if (b + n > s.size()) n = 1;
        b += n;
        cc++;
    }
    return cc;
}

static bool np_istarts_with_ci(const std::string& w, const std::string& low_prefix) {
    if (w.size() < low_prefix.size()) return false;
    for (size_t k = 0; k < low_prefix.size(); k++) {
        if (np_lower(w[k]) != low_prefix[k]) return false;
    }
    return true;
}

EXPORT char* np_autocomplete(const char* text, const char* filename, const char* forced_lang,
                             int cursor_pos, int max_results, int* out_count) {
    if (out_count) *out_count = 0;
    if (!text) return nullptr;
    std::string src(text);
    if (src.size() > 4 * 1024 * 1024) return nullptr;

    size_t cur = np_char_to_byte(src, cursor_pos);
    size_t ps = cur;
    while (ps > 0 && np_is_ident_char((unsigned char)src[ps - 1])) ps--;
    if (ps == cur) return nullptr;
    std::string prefix = src.substr(ps, cur - ps);
    if (prefix.empty() || prefix.size() > 64) return nullptr;
    std::string prefix_low = np_to_lower(prefix);

    std::string ac_fn = filename ? filename : "";
    std::string ac_fl = forced_lang ? forced_lang : "";
    NpLangId lang = np_detect_lang(ac_fn, ac_fl);
    const NpUdlDef* ac_udl = np_udl_resolve(ac_fn, ac_fl);

    std::unordered_set<std::string> kwset;
    auto add_kw_candidate = [&](const std::string& w) {
        if (w.empty() || !np_istarts_with_ci(w, prefix_low)) return;
        if (w.size() == prefix.size() && np_to_lower(w) == prefix_low) return;
        kwset.insert(w);
    };
    if (ac_udl) {
        for (const auto& w : ac_udl->keyword_words) add_kw_candidate(w);
        for (const auto& w : ac_udl->type_words) add_kw_candidate(w);
        for (const auto& w : ac_udl->builtin_words) add_kw_candidate(w);
    } else {
        for (auto* setp : np_lang_kw_sets(lang)) {
            for (auto sv : *setp) add_kw_candidate(std::string(sv));
        }
    }

    std::unordered_map<std::string, int> freq;
    freq.reserve(256);
    size_t n = src.size();
    size_t i = 0;
    while (i < n) {
        unsigned char c = (unsigned char)src[i];
        if (!np_is_ident_char(c)) { i++; continue; }
        size_t s = i;
        while (i < n && np_is_ident_char((unsigned char)src[i])) i++;
        if (!np_is_ident_start(c)) continue;
        size_t len = i - s;
        if (len < 1 || len > 64) continue;
        std::string w = src.substr(s, len);
        if (!np_istarts_with_ci(w, prefix_low)) continue;
        if (w.size() == prefix.size()) {
            bool same = true;
            for (size_t k = 0; k < w.size(); k++) {
                if (np_lower(w[k]) != prefix_low[k]) { same = false; break; }
            }
            if (same) continue;
        }
        freq[w]++;
    }

    struct NpAcCand { std::string w; int kw; int freq; bool exact; };
    std::vector<NpAcCand> cands;
    cands.reserve(freq.size() + kwset.size());
    for (auto& kv : freq) {
        NpAcCand cd;
        cd.w = kv.first;
        cd.freq = kv.second;
        cd.kw = kwset.count(kv.first) ? 1 : 0;
        cd.exact = (cd.w.compare(0, prefix.size(), prefix) == 0);
        cands.push_back(std::move(cd));
    }
    for (auto& w : kwset) {
        if (freq.find(w) != freq.end()) continue;
        NpAcCand cd;
        cd.w = w;
        cd.freq = 0;
        cd.kw = 1;
        cd.exact = (w.compare(0, prefix.size(), prefix) == 0);
        cands.push_back(std::move(cd));
    }
    sort_ac_candidates(cands);
    int limit = max_results <= 0 ? 60 : (max_results > 300 ? 300 : max_results);
    if ((int)cands.size() > limit) cands.resize((size_t)limit);
    if (cands.empty()) return nullptr;

    std::string out;
    for (size_t k = 0; k < cands.size(); k++) {
        if (k) out += '\n';
        out += cands[k].w;
    }
    if (out_count) *out_count = (int)cands.size();
    return dup_string(out, nullptr);
}

struct NpAutoSession {
    std::string prefix;
    std::string prefix_low;
    std::string carry;
    std::unordered_set<std::string> kwset;
    std::unordered_map<std::string, int> freq;
};

static void np_auto_process_token(NpAutoSession* s, const std::string& w) {
    if (w.empty() || w.size() > 64) return;
    if (!np_is_ident_start((unsigned char)w[0])) return;
    if (!np_istarts_with_ci(w, s->prefix_low)) return;
    if (w.size() == s->prefix.size()) {
        bool same = true;
        std::string wl = np_to_lower(w);
        if (wl != s->prefix_low) same = false;
        if (same) return;
    }
    s->freq[w]++;
}

EXPORT void* np_auto_session_create(const char* prefix, const char* filename, const char* forced_lang) {
    if (!prefix || !*prefix) return nullptr;
    std::string p(prefix);
    if (p.size() > 64) return nullptr;
    NpAutoSession* s = new NpAutoSession();
    s->prefix = p;
    s->prefix_low = np_to_lower(p);
    std::string ac_fn = filename ? filename : "";
    std::string ac_fl = forced_lang ? forced_lang : "";
    NpLangId lang = np_detect_lang(ac_fn, ac_fl);
    const NpUdlDef* ac_udl = np_udl_resolve(ac_fn, ac_fl);
    auto add_kw_candidate2 = [&](const std::string& w) {
        if (w.empty() || !np_istarts_with_ci(w, s->prefix_low)) return;
        if (w.size() == s->prefix.size() && np_to_lower(w) == s->prefix_low) return;
        s->kwset.insert(w);
    };
    if (ac_udl) {
        for (const auto& w : ac_udl->keyword_words) add_kw_candidate2(w);
        for (const auto& w : ac_udl->type_words) add_kw_candidate2(w);
        for (const auto& w : ac_udl->builtin_words) add_kw_candidate2(w);
    } else {
        for (auto* setp : np_lang_kw_sets(lang)) {
            for (auto sv : *setp) add_kw_candidate2(std::string(sv));
        }
    }
    s->freq.reserve(256);
    return (void*)s;
}

EXPORT void np_auto_session_feed(void* handle, const char* text) {
    if (!handle || !text) return;
    NpAutoSession* s = (NpAutoSession*)handle;
    std::string data = s->carry + text;
    s->carry.clear();
    size_t n = data.size();
    size_t i = 0;
    while (i < n) {
        unsigned char c = (unsigned char)data[i];
        if (!np_is_ident_char(c)) {
            i++;
            continue;
        }
        size_t st = i;
        while (i < n && np_is_ident_char((unsigned char)data[i])) i++;
        if (i == n) {
            size_t clen = n - st;
            if (clen <= 64) s->carry = data.substr(st);
            else s->carry.assign(65, 'a');
            break;
        }
        size_t len = i - st;
        if (len < 1 || len > 64) continue;
        np_auto_process_token(s, data.substr(st, len));
    }
}

EXPORT char* np_auto_session_finish(void* handle, int max_results, int* out_count) {
    if (out_count) *out_count = 0;
    if (!handle) return nullptr;
    NpAutoSession* s = (NpAutoSession*)handle;
    if (!s->carry.empty()) {
        if (s->carry.size() <= 64) np_auto_process_token(s, s->carry);
        s->carry.clear();
    }
    struct NpAcCand2 { std::string w; int kw; int freq; bool exact; };
    std::vector<NpAcCand2> cands;
    cands.reserve(s->freq.size() + s->kwset.size());
    for (auto& kv : s->freq) {
        NpAcCand2 cd;
        cd.w = kv.first;
        cd.freq = kv.second;
        cd.kw = s->kwset.count(kv.first) ? 1 : 0;
        cd.exact = (cd.w.compare(0, s->prefix.size(), s->prefix) == 0);
        cands.push_back(std::move(cd));
    }
    for (auto& w : s->kwset) {
        if (s->freq.find(w) != s->freq.end()) continue;
        NpAcCand2 cd;
        cd.w = w;
        cd.freq = 0;
        cd.kw = 1;
        cd.exact = (w.compare(0, s->prefix.size(), s->prefix) == 0);
        cands.push_back(std::move(cd));
    }
    sort_ac_candidates(cands);
    int limit = max_results <= 0 ? 60 : (max_results > 300 ? 300 : max_results);
    if ((int)cands.size() > limit) cands.resize((size_t)limit);
    if (cands.empty()) return nullptr;
    std::string out;
    for (size_t k = 0; k < cands.size(); k++) {
        if (k) out += '\n';
        out += cands[k].w;
    }
    if (out_count) *out_count = (int)cands.size();
    return dup_string(out, nullptr);
}

EXPORT void np_auto_session_destroy(void* handle) {
    if (!handle) return;
    delete (NpAutoSession*)handle;
}

struct NpMcCur {
    int a;
    int b;
};

struct NpMcEdit {
    int cursor_idx;
    int s;
    int e;
    std::string text;
    int new_a_rel;
    int new_b_rel;
};

struct NpMcOpInfo {
    int sl, sc, el, ec;
    std::string text;
};

static std::string np_mc_json_escape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    static const char* hex = "0123456789abcdef";
    for (unsigned char c : s) {
        if (c == '"') out += "\\\"";
        else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c == '\b') out += "\\b";
        else if (c == '\f') out += "\\f";
        else if (c < 0x20) {
            out += "\\u00";
            out += hex[(c >> 4) & 0xF];
            out += hex[c & 0xF];
        } else {
            out += (char)c;
        }
    }
    return out;
}

static std::vector<int> np_mc_build_lines(const std::string& s) {
    std::vector<int> starts;
    starts.push_back(0);
    for (int i = 0; i < (int)s.size(); i++) {
        if (s[i] == '\n') starts.push_back(i + 1);
    }
    return starts;
}

static void np_mc_line_bounds(const std::string& text, const std::vector<int>& starts,
                              int li, int& ls, int& le) {
    ls = starts[li];
    le = (li + 1 < (int)starts.size()) ? starts[li + 1] - 1 : (int)text.size();
}

static int np_mc_prev_cp(const std::string& s, int pos) {
    if (pos <= 0) return 0;
    if (pos > (int)s.size()) pos = (int)s.size();
    int p = pos - 1;
    while (p > 0 && (((unsigned char)s[p]) & 0xC0) == 0x80) p--;
    return p;
}

static int np_mc_next_cp(const std::string& s, int pos) {
    if (pos < 0) pos = 0;
    if (pos >= (int)s.size()) return (int)s.size();
    size_t n = utf8_len((unsigned char)s[pos]);
    int np = pos + (int)n;
    if (np > (int)s.size()) np = (int)s.size();
    return np;
}

static int np_mc_decode_cp(const std::string& s, int pos) {
    if (pos < 0 || pos >= (int)s.size()) return 0;
    unsigned char c = (unsigned char)s[pos];
    if (c < 0x80) return (int)c;
    size_t n = utf8_len(c);
    int cp = 0;
    if (n == 2) cp = c & 0x1F;
    else if (n == 3) cp = c & 0x0F;
    else if (n == 4) cp = c & 0x07;
    else return (int)c;
    for (size_t k = 1; k < n && pos + (int)k < (int)s.size(); k++) {
        cp = (cp << 6) | ((unsigned char)s[pos + (int)k] & 0x3F);
    }
    return cp;
}

static bool np_mc_is_space_cp(int cp) {
    if (cp == ' ' || cp == '\t' || cp == '\n' || cp == '\r' || cp == '\v' || cp == '\f') return true;
    if (cp == 0x00A0 || cp == 0x1680) return true;
    if (cp >= 0x2000 && cp <= 0x200A) return true;
    if (cp == 0x2028 || cp == 0x2029 || cp == 0x202F || cp == 0x205F || cp == 0x3000) return true;
    return false;
}

static bool np_mc_is_word_cp(int cp) {
    if (cp >= 128) return true;
    return (cp >= 'a' && cp <= 'z') || (cp >= 'A' && cp <= 'Z') ||
           (cp >= '0' && cp <= '9') || cp == '_';
}

static void np_mc_byte_to_lc(const std::string& text, const std::vector<int>& starts,
                             int byte, int& line, int& col) {
    if (byte < 0) byte = 0;
    if (byte > (int)text.size()) byte = (int)text.size();
    int li = (int)(std::upper_bound(starts.begin(), starts.end(), byte) - starts.begin()) - 1;
    if (li < 0) li = 0;
    int ls, le;
    np_mc_line_bounds(text, starts, li, ls, le);
    int limit = byte < le ? byte : le;
    int p = ls;
    int c = 0;
    while (p < limit) {
        p = np_mc_next_cp(text, p);
        c++;
    }
    line = li + 1;
    col = c;
}

static int np_mc_lc_to_byte(const std::string& text, const std::vector<int>& starts,
                            int line1, int col0) {
    int total = (int)starts.size();
    int li = line1 - 1;
    if (li < 0) li = 0;
    if (li >= total) li = total - 1;
    if (col0 < 0) col0 = 0;
    int ls, le;
    np_mc_line_bounds(text, starts, li, ls, le);
    int p = ls;
    int c = 0;
    while (p < le && c < col0) {
        p = np_mc_next_cp(text, p);
        c++;
    }
    return p;
}

static void np_mc_dedupe(std::vector<NpMcCur>& curs) {
    if (curs.empty()) return;
    std::vector<NpMcCur> out;
    std::vector<std::pair<int, int>> seen;
    for (const auto& c : curs) {
        int s = std::min(c.a, c.b);
        int e = std::max(c.a, c.b);
        bool dup = false;
        for (const auto& k : seen) {
            if (k.first == s && k.second == e) { dup = true; break; }
        }
        if (!dup) {
            seen.push_back(std::make_pair(s, e));
            out.push_back(c);
        }
    }
    if (out.empty()) out.push_back(curs[0]);
    curs.swap(out);
}

static int np_mc_word_left(const std::string& text, int pos) {
    while (pos > 0) {
        int p = np_mc_prev_cp(text, pos);
        if (!np_mc_is_space_cp(np_mc_decode_cp(text, p))) break;
        pos = p;
    }
    while (pos > 0) {
        int p = np_mc_prev_cp(text, pos);
        if (np_mc_is_space_cp(np_mc_decode_cp(text, p))) break;
        pos = p;
    }
    return pos;
}

static int np_mc_word_right(const std::string& text, int pos) {
    int n = (int)text.size();
    while (pos < n && !np_mc_is_space_cp(np_mc_decode_cp(text, pos))) {
        pos = np_mc_next_cp(text, pos);
    }
    while (pos < n && np_mc_is_space_cp(np_mc_decode_cp(text, pos))) {
        pos = np_mc_next_cp(text, pos);
    }
    return pos;
}

static int np_mc_vert(const std::string& text, const std::vector<int>& starts,
                      int pos, int delta) {
    int line, col;
    np_mc_byte_to_lc(text, starts, pos, line, col);
    int total = (int)starts.size();
    int tl = line + delta;
    if (tl < 1) tl = 1;
    if (tl > total) tl = total;
    return np_mc_lc_to_byte(text, starts, tl, col);
}

static int np_mc_move_pos(const std::string& text, const std::vector<int>& starts,
                          int pos, const std::string& ks, bool ctrl, int page_lines) {
    if (ks == "Left") return ctrl ? np_mc_word_left(text, pos) : np_mc_prev_cp(text, pos);
    if (ks == "Right") return ctrl ? np_mc_word_right(text, pos) : np_mc_next_cp(text, pos);
    if (ks == "Up") return np_mc_vert(text, starts, pos, -1);
    if (ks == "Down") return np_mc_vert(text, starts, pos, 1);
    if (ks == "Prior") return np_mc_vert(text, starts, pos, -page_lines);
    if (ks == "Next") return np_mc_vert(text, starts, pos, page_lines);
    if (ks == "Home") {
        if (ctrl) return 0;
        int line, col;
        np_mc_byte_to_lc(text, starts, pos, line, col);
        return starts[line - 1];
    }
    if (ks == "End") {
        if (ctrl) return (int)text.size();
        int line, col;
        np_mc_byte_to_lc(text, starts, pos, line, col);
        int ls, le;
        np_mc_line_bounds(text, starts, line - 1, ls, le);
        return le;
    }
    return pos;
}

static std::string np_mc_indent_for_line(const std::string& line, int indent_size) {
    std::string indent;
    size_t i = 0;
    while (i < line.size() && (line[i] == ' ' || line[i] == '\t')) {
        indent += line[i];
        i++;
    }
    std::string stripped = line.substr(i);
    if (!stripped.empty() && stripped[0] == '}') {
        if (indent.length() >= (size_t)indent_size)
            indent = indent.substr(0, indent.length() - indent_size);
    }
    size_t end = line.find_last_not_of(" \t\r\n");
    if (end != std::string::npos && line[end] == '{')
        indent += std::string(indent_size, ' ');
    return indent;
}

static bool np_mc_pair_close(char open_ch, char close_ch) {
    if (open_ch == '(') return close_ch == ')';
    if (open_ch == '[') return close_ch == ']';
    if (open_ch == '{') return close_ch == '}';
    if (open_ch == '"') return close_ch == '"';
    if (open_ch == '\'') return close_ch == '\'';
    return false;
}

static bool np_mc_pair_map_close(char ch, char& close_ch) {
    if (ch == '(') { close_ch = ')'; return true; }
    if (ch == '[') { close_ch = ']'; return true; }
    if (ch == '{') { close_ch = '}'; return true; }
    if (ch == '"') { close_ch = '"'; return true; }
    if (ch == '\'') { close_ch = '\''; return true; }
    return false;
}

EXPORT char* np_mc_exec(const char* text_in, const int* cur_xy, int cur_count,
                        const char* cmd_in, const char* arg_in,
                        int indent_size, int auto_cpp, int page_lines,
                        int flags, int* out_len) {
    if (out_len) *out_len = 0;
    std::string text = text_in ? text_in : "";
    std::string cmd = cmd_in ? cmd_in : "";
    std::string arg = arg_in ? arg_in : "";
    if (indent_size <= 0) indent_size = 4;
    if (page_lines <= 0) page_lines = 20;
    bool shift = (flags & 1) != 0;
    bool ctrl = (flags & 2) != 0;

    std::vector<int> starts = np_mc_build_lines(text);
    std::vector<NpMcCur> curs;
    if (cur_xy && cur_count > 0) {
        for (int i = 0; i < cur_count; i++) {
            const int* p = cur_xy + i * 4;
            int a = np_mc_lc_to_byte(text, starts, p[0], p[1]);
            int b = np_mc_lc_to_byte(text, starts, p[2], p[3]);
            curs.push_back({a, b});
        }
    }
    if (curs.empty()) curs.push_back({0, 0});

    bool handled = true;
    bool changed = false;
    bool has_clip = false;
    std::string clip;
    std::vector<NpMcEdit> edits;
    std::vector<NpMcCur> cursors = curs;

    if (cmd == "move") {
        std::vector<NpMcCur> moved;
        for (const auto& c : curs) {
            int anchor, active;
            if (shift) {
                anchor = c.a;
                active = np_mc_move_pos(text, starts, c.b, arg, ctrl, page_lines);
            } else {
                int lo = std::min(c.a, c.b);
                int hi = std::max(c.a, c.b);
                int np = lo;
                if (lo != hi) {
                    if (arg == "Left") np = lo;
                    else if (arg == "Right") np = hi;
                    else if (arg == "Up" || arg == "Home" || arg == "Prior")
                        np = np_mc_move_pos(text, starts, lo, arg, ctrl, page_lines);
                    else
                        np = np_mc_move_pos(text, starts, hi, arg, ctrl, page_lines);
                } else {
                    np = np_mc_move_pos(text, starts, lo, arg, ctrl, page_lines);
                }
                anchor = active = np;
            }
            moved.push_back({anchor, active});
        }
        cursors = moved;
    } else if (cmd == "insert") {
        if (arg.empty()) {
            handled = false;
        } else {
            char open_ch = 0;
            char close_ch = 0;
            bool is_pair = arg.size() == 1 && np_mc_pair_map_close(arg[0], close_ch);
            if (is_pair) open_ch = arg[0];
            for (int i = 0; i < (int)curs.size(); i++) {
                int s = std::min(curs[i].a, curs[i].b);
                int e = std::max(curs[i].a, curs[i].b);
                NpMcEdit ed;
                ed.cursor_idx = i;
                ed.s = s;
                ed.e = e;
                if (is_pair) {
                    if (s != e) {
                        std::string selected = text.substr((size_t)s, (size_t)(e - s));
                        ed.text = std::string(1, open_ch) + selected + std::string(1, close_ch);
                        ed.new_a_rel = 1;
                        ed.new_b_rel = 1 + (int)selected.size();
                    } else {
                        ed.text = std::string(1, open_ch) + std::string(1, close_ch);
                        ed.new_a_rel = 1;
                        ed.new_b_rel = 1;
                    }
                } else {
                    ed.text = arg;
                    ed.new_a_rel = (int)arg.size();
                    ed.new_b_rel = (int)arg.size();
                }
                edits.push_back(ed);
            }
            changed = true;
        }
    } else if (cmd == "backspace") {
        for (int i = 0; i < (int)curs.size(); i++) {
            int s = std::min(curs[i].a, curs[i].b);
            int e = std::max(curs[i].a, curs[i].b);
            if (s != e) {
                NpMcEdit ed = {i, s, e, "", 0, 0};
                edits.push_back(ed);
                continue;
            }
            if (s <= 0) continue;
            int prev = np_mc_prev_cp(text, s);
            int next = np_mc_next_cp(text, s);
            char left_ch = text[prev];
            char right_ch = s < (int)text.size() ? text[s] : 0;
            if (s < (int)text.size() && np_mc_pair_close(left_ch, right_ch)) {
                NpMcEdit ed = {i, prev, next, "", 0, 0};
                edits.push_back(ed);
            } else {
                NpMcEdit ed = {i, prev, s, "", 0, 0};
                edits.push_back(ed);
            }
        }
        changed = !edits.empty();
        if (!changed) handled = true;
    } else if (cmd == "delete") {
        for (int i = 0; i < (int)curs.size(); i++) {
            int s = std::min(curs[i].a, curs[i].b);
            int e = std::max(curs[i].a, curs[i].b);
            if (s != e) {
                NpMcEdit ed = {i, s, e, "", 0, 0};
                edits.push_back(ed);
            } else if (s < (int)text.size()) {
                int next = np_mc_next_cp(text, s);
                NpMcEdit ed = {i, s, next, "", 0, 0};
                edits.push_back(ed);
            }
        }
        changed = !edits.empty();
    } else if (cmd == "enter") {
        for (int i = 0; i < (int)curs.size(); i++) {
            int s = std::min(curs[i].a, curs[i].b);
            int e = std::max(curs[i].a, curs[i].b);
            std::string indent;
            if (auto_cpp) {
                int line, col;
                np_mc_byte_to_lc(text, starts, s, line, col);
                int ls, le;
                np_mc_line_bounds(text, starts, line - 1, ls, le);
                std::string line_text = text.substr((size_t)ls, (size_t)(le - ls));
                indent = np_mc_indent_for_line(line_text, indent_size);
            }
            std::string txt = "\n" + indent;
            NpMcEdit ed = {i, s, e, txt, (int)txt.size(), (int)txt.size()};
            edits.push_back(ed);
        }
        changed = true;
    } else if (cmd == "tab") {
        bool any_sel = false;
        for (const auto& c : curs) if (c.a != c.b) { any_sel = true; break; }
        std::string spaces((size_t)indent_size, ' ');
        if (!any_sel) {
            for (int i = 0; i < (int)curs.size(); i++) {
                int p = curs[i].b;
                NpMcEdit ed = {i, p, p, spaces, indent_size, indent_size};
                edits.push_back(ed);
            }
            changed = true;
        } else {
            std::vector<char> marked(starts.size(), 0);
            for (const auto& c : curs) {
                int lo = std::min(c.a, c.b);
                int hi = std::max(c.a, c.b);
                int l1, c1, l2, c2;
                np_mc_byte_to_lc(text, starts, lo, l1, c1);
                np_mc_byte_to_lc(text, starts, hi, l2, c2);
                if (l2 > l1 && c2 == 0) l2--;
                for (int ln = l1; ln <= l2; ln++) {
                    if (ln >= 1 && ln <= (int)starts.size()) marked[ln - 1] = 1;
                }
            }
            for (int li = 0; li < (int)starts.size(); li++) {
                if (!marked[li]) continue;
                NpMcEdit ed = {-1, starts[li], starts[li], spaces, 0, 0};
                edits.push_back(ed);
            }
            changed = !edits.empty();
        }
    } else if (cmd == "indent") {
        std::vector<char> marked(starts.size(), 0);
        for (const auto& c : curs) {
            int lo = std::min(c.a, c.b);
            int hi = std::max(c.a, c.b);
            int l1, c1, l2, c2;
            np_mc_byte_to_lc(text, starts, lo, l1, c1);
            np_mc_byte_to_lc(text, starts, hi, l2, c2);
            if (l2 > l1 && c2 == 0) l2--;
            for (int ln = l1; ln <= l2; ln++) {
                if (ln >= 1 && ln <= (int)starts.size()) marked[ln - 1] = 1;
            }
        }
        std::string spaces((size_t)indent_size, ' ');
        for (int li = 0; li < (int)starts.size(); li++) {
            if (!marked[li]) continue;
            edits.push_back({-1, starts[li], starts[li], spaces, 0, 0});
        }
        changed = !edits.empty();
    } else if (cmd == "dedent") {
        std::vector<char> marked(starts.size(), 0);
        for (const auto& c : curs) {
            int lo = std::min(c.a, c.b);
            int hi = std::max(c.a, c.b);
            int l1, c1, l2, c2;
            np_mc_byte_to_lc(text, starts, lo, l1, c1);
            np_mc_byte_to_lc(text, starts, hi, l2, c2);
            if (l2 > l1 && c2 == 0) l2--;
            for (int ln = l1; ln <= l2; ln++) {
                if (ln >= 1 && ln <= (int)starts.size()) marked[ln - 1] = 1;
            }
        }
        for (int li = 0; li < (int)starts.size(); li++) {
            if (!marked[li]) continue;
            int ls, le;
            np_mc_line_bounds(text, starts, li, ls, le);
            int cnt = 0;
            if (ls < le && text[ls] == '\t') {
                cnt = 1;
            } else {
                while (ls + cnt < le && text[ls + cnt] == ' ' && cnt < indent_size) cnt++;
            }
            if (cnt > 0) {
                NpMcEdit ed = {-1, ls, ls + cnt, "", 0, 0};
                edits.push_back(ed);
            }
        }
        changed = !edits.empty();
    } else if (cmd == "paste") {
        if (arg.empty()) {
            handled = false;
        } else {
            for (int i = 0; i < (int)curs.size(); i++) {
                int s = std::min(curs[i].a, curs[i].b);
                int e = std::max(curs[i].a, curs[i].b);
                NpMcEdit ed = {i, s, e, arg, (int)arg.size(), (int)arg.size()};
                edits.push_back(ed);
            }
            changed = true;
        }
    } else if (cmd == "copy" || cmd == "cut") {
        std::vector<std::pair<int, int>> ranges;
        for (const auto& c : curs) {
            if (c.a != c.b) {
                ranges.push_back(std::make_pair(std::min(c.a, c.b), std::max(c.a, c.b)));
            }
        }
        std::sort(ranges.begin(), ranges.end());
        if (!ranges.empty()) {
            std::string joined;
            for (size_t k = 0; k < ranges.size(); k++) {
                if (k) joined += "\n";
                joined += text.substr((size_t)ranges[k].first,
                                      (size_t)(ranges[k].second - ranges[k].first));
            }
            has_clip = true;
            clip = joined;
        }
        if (cmd == "cut" && has_clip) {
            for (int i = 0; i < (int)curs.size(); i++) {
                int s = std::min(curs[i].a, curs[i].b);
                int e = std::max(curs[i].a, curs[i].b);
                if (s != e) {
                    NpMcEdit ed = {i, s, e, "", 0, 0};
                    edits.push_back(ed);
                }
            }
            changed = !edits.empty();
        }
    } else if (cmd == "add_at") {
        int line = 1, col = 0;
        size_t comma = arg.find(',');
        if (comma != std::string::npos) {
            line = atoi(arg.substr(0, comma).c_str());
            col = atoi(arg.substr(comma + 1).c_str());
        }
        int t = np_mc_lc_to_byte(text, starts, line, col);
        bool dup = false;
        for (const auto& c : curs) {
            int cs = std::min(c.a, c.b);
            int ce = std::max(c.a, c.b);
            if (cs == t && ce == t) { dup = true; break; }
        }
        if (!dup) cursors.push_back({t, t});
    } else if (cmd == "add_above" || cmd == "add_below") {
        bool have = false;
        int top_line = 0, top_col = 0, bottom_line = 0, bottom_col = 0;
        for (const auto& c : curs) {
            int ln, cl;
            np_mc_byte_to_lc(text, starts, c.b, ln, cl);
            if (!have) {
                have = true;
                top_line = bottom_line = ln;
                top_col = bottom_col = cl;
            } else {
                if (ln < top_line || (ln == top_line && cl < top_col)) {
                    top_line = ln; top_col = cl;
                }
                if (ln > bottom_line || (ln == bottom_line && cl > bottom_col)) {
                    bottom_line = ln; bottom_col = cl;
                }
            }
        }
        int target_line = 0, target_col = 0;
        if (have) {
            if (cmd == "add_above") {
                target_line = top_line - 1;
                target_col = top_col;
            } else {
                target_line = bottom_line + 1;
                target_col = bottom_col;
            }
        }
        int total = (int)starts.size();
        if (!have || target_line < 1 || target_line > total) {
            handled = false;
        } else {
            int t = np_mc_lc_to_byte(text, starts, target_line, target_col);
            bool dup = false;
            for (const auto& c : curs) {
                int cs = std::min(c.a, c.b);
                int ce = std::max(c.a, c.b);
                if (cs == t && ce == t) { dup = true; break; }
            }
            if (!dup) cursors.push_back({t, t});
        }
    } else if (cmd == "add_next") {
        if (curs[0].a != curs[0].b) {
            int ps = std::min(curs[0].a, curs[0].b);
            int pe = std::max(curs[0].a, curs[0].b);
            std::string needle = text.substr((size_t)ps, (size_t)(pe - ps));
            int cp_len = 0;
            for (int p = 0; p < (int)needle.size(); p = np_mc_next_cp(needle, p)) cp_len++;
            if (needle.empty() || needle.find('\n') != std::string::npos || cp_len > 200) {
                handled = false;
            } else {
                std::vector<std::pair<int, int>> existing;
                int max_end = 0;
                for (const auto& c : curs) {
                    int cs = std::min(c.a, c.b);
                    int ce = std::max(c.a, c.b);
                    existing.push_back(std::make_pair(cs, ce));
                    if (ce > max_end) max_end = ce;
                }
                std::vector<int> positions;
                int step = std::max(1, (int)needle.size());
                size_t p = text.find(needle, 0);
                while (p != std::string::npos) {
                    positions.push_back((int)p);
                    p = text.find(needle, p + (size_t)step);
                }
                int picked = -1;
                for (int pos : positions) {
                    std::pair<int, int> pair(pos, pos + (int)needle.size());
                    if (pos >= max_end &&
                        std::find(existing.begin(), existing.end(), pair) == existing.end()) {
                        picked = pos;
                        break;
                    }
                }
                if (picked < 0) {
                    for (int pos : positions) {
                        std::pair<int, int> pair(pos, pos + (int)needle.size());
                        if (std::find(existing.begin(), existing.end(), pair) == existing.end()) {
                            picked = pos;
                            break;
                        }
                    }
                }
                if (picked < 0) {
                    handled = false;
                } else {
                    cursors.push_back({picked, picked + (int)needle.size()});
                }
            }
        } else {
            int off = curs[0].b;
            int base = -1;
            if (off > 0) {
                int prev = np_mc_prev_cp(text, off);
                if (np_mc_is_word_cp(np_mc_decode_cp(text, prev))) base = off;
            }
            if (base < 0 && off < (int)text.size()) {
                if (np_mc_is_word_cp(np_mc_decode_cp(text, off))) base = off;
            }
            if (base < 0) {
                handled = false;
            } else {
                int start = base;
                while (start > 0) {
                    int prev = np_mc_prev_cp(text, start);
                    if (!np_mc_is_word_cp(np_mc_decode_cp(text, prev))) break;
                    start = prev;
                }
                int end = base;
                while (end < (int)text.size() && np_mc_is_word_cp(np_mc_decode_cp(text, end))) {
                    end = np_mc_next_cp(text, end);
                }
                if (start == end) {
                    handled = false;
                } else {
                    cursors[0].a = start;
                    cursors[0].b = end;
                }
            }
        }
    } else if (cmd == "box_select") {
        int al = 1, ac = 0, bl = 1, bc = 0;
        if (sscanf(arg.c_str(), "%d,%d,%d,%d", &al, &ac, &bl, &bc) != 4) {
            handled = false;
        } else {
            int total = (int)starts.size();
            al = std::max(1, std::min(al, total));
            bl = std::max(1, std::min(bl, total));
            ac = std::max(0, ac);
            bc = std::max(0, bc);
            int l1 = std::min(al, bl);
            int l2 = std::max(al, bl);
            int c1 = std::min(ac, bc);
            int c2 = std::max(ac, bc);
            auto line_range = [&](int line) -> NpMcCur {
                int ls, le;
                np_mc_line_bounds(text, starts, line - 1, ls, le);
                int len = 0;
                for (int p = ls; p < le; p = np_mc_next_cp(text, p)) len++;
                int sc = std::min(c1, len);
                int ec = std::min(c2, len);
                int sb = np_mc_lc_to_byte(text, starts, line, sc);
                int eb = np_mc_lc_to_byte(text, starts, line, ec);
                return {sb, eb};
            };
            cursors.clear();
            cursors.push_back(line_range(bl));
            for (int ln = l1; ln <= l2; ln++) {
                if (ln == bl) continue;
                cursors.push_back(line_range(ln));
            }
        }
    } else if (cmd == "dedupe") {
    } else {
        handled = false;
    }

    std::vector<NpMcOpInfo> ops_info;
    std::vector<NpMcCur> final_cur = cursors;
    std::string final_text = text;
    std::vector<int> final_starts = starts;

    if (!edits.empty()) {
        std::sort(edits.begin(), edits.end(), [](const NpMcEdit& a, const NpMcEdit& b) {
            if (a.s != b.s) return a.s > b.s;
            return a.e > b.e;
        });
        std::vector<NpMcEdit> kept;
        int last_start = -1;
        for (const auto& ed : edits) {
            if (last_start >= 0 && ed.e > last_start) continue;
            kept.push_back(ed);
            last_start = ed.s;
        }
        for (const auto& ed : kept) {
            int sl, sc, el, ec;
            np_mc_byte_to_lc(text, starts, ed.s, sl, sc);
            np_mc_byte_to_lc(text, starts, ed.e, el, ec);
            ops_info.push_back({sl, sc, el, ec, ed.text});
        }
        std::string work = text;
        std::vector<NpMcCur> sim = curs;
        for (const auto& ed : kept) {
            int del_len = ed.e - ed.s;
            work.replace((size_t)ed.s, (size_t)del_len, ed.text);
            int delta = (int)ed.text.size() - del_len;
            for (int j = 0; j < (int)sim.size(); j++) {
                if (j == ed.cursor_idx) continue;
                auto adjust = [&](int p) -> int {
                    if (p >= ed.e) return p + delta;
                    if (p > ed.s && p < ed.e) {
                        return ed.s + std::min(p - ed.s, (int)ed.text.size());
                    }
                    return p;
                };
                sim[j].a = adjust(sim[j].a);
                sim[j].b = adjust(sim[j].b);
            }
            if (ed.cursor_idx >= 0 && ed.cursor_idx < (int)sim.size()) {
                sim[ed.cursor_idx].a = ed.s + ed.new_a_rel;
                sim[ed.cursor_idx].b = ed.s + ed.new_b_rel;
            }
        }
        final_cur = sim;
        final_text = work;
        final_starts = np_mc_build_lines(final_text);
        changed = !kept.empty();
    }

    np_mc_dedupe(final_cur);

    std::string out = "{\"ok\":1,\"handled\":";
    out += handled ? "1" : "0";
    out += ",\"changed\":";
    out += changed ? "1" : "0";
    out += ",\"has_clipboard\":";
    out += has_clip ? "1" : "0";
    out += ",\"clipboard\":\"";
    out += np_mc_json_escape(clip);
    out += "\",\"ops\":[";
    for (size_t i = 0; i < ops_info.size(); i++) {
        if (i) out += ",";
        const auto& op = ops_info[i];
        out += "{\"sl\":" + std::to_string(op.sl) +
               ",\"sc\":" + std::to_string(op.sc) +
               ",\"el\":" + std::to_string(op.el) +
               ",\"ec\":" + std::to_string(op.ec) +
               ",\"text\":\"" + np_mc_json_escape(op.text) + "\"}";
    }
    out += "],\"cursors\":[";
    for (size_t i = 0; i < final_cur.size(); i++) {
        if (i) out += ",";
        int al, ac, bl, bc;
        np_mc_byte_to_lc(final_text, final_starts, final_cur[i].a, al, ac);
        np_mc_byte_to_lc(final_text, final_starts, final_cur[i].b, bl, bc);
        out += "[" + std::to_string(al) + "," + std::to_string(ac) + "," +
               std::to_string(bl) + "," + std::to_string(bc) + "]";
    }
    out += "]}";
    return dup_string(out, out_len);
}

static std::string np_ascii_lower(const char* p) {
    std::string out;
    if (!p) return out;
    while (*p) {
        unsigned char c = (unsigned char)*p++;
        if (c >= 'A' && c <= 'Z') c = (unsigned char)(c + 32);
        out.push_back((char)c);
    }
    return out;
}

static int np_cmd_match_score(const std::string& text, const std::string& tok) {
    if (tok.empty()) return 0;
    size_t pos = text.find(tok);
    if (pos != std::string::npos) {
        int s = 1000;
        if (pos == 0) s += 300;
        else {
            char prev = text[pos - 1];
            if (prev == ' ' || prev == '>' || prev == '/' || prev == '-' ||
                prev == '(' || prev == ':' || prev == '\t') s += 200;
        }
        s -= (int)std::min<size_t>(pos, 300);
        return s;
    }
    size_t ti = 0;
    int gaps = 0;
    int prev = -1;
    for (char c : tok) {
        size_t found = text.find(c, ti);
        if (found == std::string::npos) return -1;
        if (prev >= 0) gaps += (int)(found - (size_t)prev - 1);
        prev = (int)found;
        ti = found + 1;
    }
    return std::max(1, 200 - gaps);
}

EXPORT int* np_filter_commands(const char* const* labels, const char* const* menus,
                               const char* const* accels, int count,
                               const char* query, int* out_count) {
    if (out_count) *out_count = 0;
    if (count <= 0 || !labels || !menus || !accels) return nullptr;
    std::string q = np_ascii_lower(query);
    std::vector<std::string> tokens;
    size_t qi = 0;
    while (qi < q.size()) {
        while (qi < q.size() && std::isspace((unsigned char)q[qi])) qi++;
        size_t start = qi;
        while (qi < q.size() && !std::isspace((unsigned char)q[qi])) qi++;
        if (qi > start) tokens.push_back(q.substr(start, qi - start));
    }
    struct NpScored { int idx; int score; };
    std::vector<NpScored> scored;
    scored.reserve((size_t)count);
    for (int i = 0; i < count; i++) {
        std::string lab = np_ascii_lower(labels[i]);
        std::string menu = np_ascii_lower(menus[i]);
        std::string acc = np_ascii_lower(accels[i]);
        if (tokens.empty()) {
            scored.push_back({i, 0});
            continue;
        }
        bool ok = true;
        int total = 0;
        for (const auto& tok : tokens) {
            int bl = np_cmd_match_score(lab, tok);
            int bm = np_cmd_match_score(menu, tok);
            int ba = np_cmd_match_score(acc, tok);
            if (bl < 0 && bm < 0 && ba < 0) {
                ok = false;
                break;
            }
            if (bl >= 0) total += bl * 3;
            if (bm >= 0) total += bm;
            if (ba >= 0) total += ba;
        }
        if (!ok) continue;
        if (lab == q) total += 6000;
        else if (lab.rfind(q, 0) == 0) total += 4000;
        else if (lab.find(q) != std::string::npos) total += 3000;
        if (!menu.empty() && menu.find(q) != std::string::npos) total += 500;
        if (!acc.empty() && acc.find(q) != std::string::npos) total += 500;
        scored.push_back({i, total});
    }
    std::stable_sort(scored.begin(), scored.end(), [](const NpScored& a, const NpScored& b) {
        if (a.score != b.score) return a.score > b.score;
        return a.idx < b.idx;
    });
    int n = (int)scored.size();
    if (n == 0) return nullptr;
    int* out = (int*)malloc((size_t)n * sizeof(int));
    if (!out) return nullptr;
    for (int i = 0; i < n; i++) out[i] = scored[i].idx;
    if (out_count) *out_count = n;
    return out;
}

static bool np_native_space(unsigned char c) {
    return c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == '\f' || c == '\v';
}

static std::string np_native_rtrim(const std::string& s) {
    size_t e = s.size();
    while (e > 0 && np_native_space((unsigned char)s[e - 1])) e--;
    return s.substr(0, e);
}

static std::string np_native_trim(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && np_native_space((unsigned char)s[a])) a++;
    while (b > a && np_native_space((unsigned char)s[b - 1])) b--;
    return s.substr(a, b - a);
}

static std::string np_native_lower(const std::string& s) {
    std::string out = s;
    for (char& c : out) {
        unsigned char u = (unsigned char)c;
        if (u >= 'A' && u <= 'Z') c = (char)(u + 32);
    }
    return out;
}

static std::string np_native_strip_ansi(const std::string& in) {
    std::string out;
    out.reserve(in.size());
    size_t i = 0, n = in.size();
    while (i < n) {
        if (in[i] == '\x1b' && i + 1 < n && in[i + 1] == '[') {
            size_t j = i + 2;
            while (j < n) {
                unsigned char c = (unsigned char)in[j];
                if ((c >= '0' && c <= '9') || c == ';' || c == '?') j++;
                else break;
            }
            if (j < n && ((in[j] >= 'A' && in[j] <= 'Z') || (in[j] >= 'a' && in[j] <= 'z'))) {
                i = j + 1;
                continue;
            }
        }
        out.push_back(in[i]);
        i++;
    }
    return out;
}

EXPORT char* np_strip_ansi(const char* text, int* out_len) {
    std::string s = np_native_strip_ansi(text ? std::string(text) : std::string());
    return dup_string(s, out_len);
}

static bool np_native_digits_int(const std::string& digits, long long& out) {
    if (digits.empty()) return false;
    long long v = 0;
    for (char c : digits) {
        if (c < '0' || c > '9') return false;
        if (v < 900000000000000000LL) v = v * 10 + (c - '0');
    }
    out = v;
    return true;
}

static bool np_native_parse_diag_line(const std::string& line, std::string& file,
                                      long long& src_line, bool& has_col, long long& src_col,
                                      std::string& level, std::string& msg) {
    size_t n = line.size();
    for (size_t c = 1; c < n; c++) {
        if (line[c] != ':') continue;
        size_t p = c + 1;
        if (p >= n || line[p] < '0' || line[p] > '9') continue;
        size_t ls = p;
        while (p < n && line[p] >= '0' && line[p] <= '9') p++;
        std::string ldigits = line.substr(ls, p - ls);
        if (p >= n || line[p] != ':') continue;
        p++;
        bool hc = false;
        std::string cdigits;
        if (p < n && line[p] >= '0' && line[p] <= '9') {
            size_t cs = p;
            while (p < n && line[p] >= '0' && line[p] <= '9') p++;
            if (p >= n || line[p] != ':') continue;
            hc = true;
            cdigits = line.substr(cs, p - cs);
            p++;
        }
        size_t ws = p;
        while (ws < n && np_native_space((unsigned char)line[ws])) ws++;
        std::string lvl;
        size_t lvl_len = 0;
        if (line.compare(ws, 12, "fatal error:") == 0) { lvl = "fatal error"; lvl_len = 12; }
        else if (line.compare(ws, 6, "error:") == 0) { lvl = "error"; lvl_len = 6; }
        else if (line.compare(ws, 8, "warning:") == 0) { lvl = "warning"; lvl_len = 8; }
        else if (line.compare(ws, 5, "note:") == 0) { lvl = "note"; lvl_len = 5; }
        else continue;
        long long lv = 0, cv = 1;
        if (!np_native_digits_int(ldigits, lv)) continue;
        if (hc && !np_native_digits_int(cdigits, cv)) continue;
        size_t mp = ws + lvl_len;
        while (mp < n && np_native_space((unsigned char)line[mp])) mp++;
        file = line.substr(0, c);
        src_line = lv < 1 ? 1 : lv;
        has_col = hc;
        src_col = cv < 1 ? 1 : cv;
        level = lvl;
        msg = line.substr(mp);
        return true;
    }
    return false;
}

static std::string np_native_norm_path(const std::string& raw_path, const std::string& base_dir) {
    std::string raw = np_native_trim(raw_path);
    size_t a = 0, b = raw.size();
    while (a < b && raw[a] == '"') a++;
    while (b > a && raw[b - 1] == '"') b--;
    raw = raw.substr(a, b - a);
    if (raw.empty()) return "";
    std::error_code ec;
    fs::path p = np_folder_from_utf8(raw);
    fs::path norm;
    if (p.is_absolute() || base_dir.empty()) norm = p.lexically_normal();
    else norm = (np_folder_from_utf8(base_dir) / p).lexically_normal();
    norm.make_preferred();
    return np_folder_to_utf8(norm);
}

static std::string np_native_display_path(const std::string& abs_utf8, const std::string& base_dir) {
    if (abs_utf8.empty()) return "";
    if (base_dir.empty()) return abs_utf8;
    std::error_code ec;
    fs::path ap = np_folder_from_utf8(abs_utf8);
    fs::path ab = np_folder_from_utf8(base_dir);
    fs::path ap_abs = fs::absolute(ap, ec);
    if (!ec) ap = ap_abs;
    ec.clear();
    fs::path ab_abs = fs::absolute(ab, ec);
    if (!ec) ab = ab_abs;
    fs::path ap_norm = ap.lexically_normal();
    ap_norm.make_preferred();
    fs::path ab_norm = ab.lexically_normal();
    ab_norm.make_preferred();
    fs::path rel = ap_norm.lexically_relative(ab_norm);
    if (!rel.empty() && !rel.is_absolute()) {
        rel.make_preferred();
        std::string rs = np_folder_to_utf8(rel);
        if (rs != ".." && rs.rfind("../", 0) != 0 && rs.rfind("..\\", 0) != 0) return rs;
    }
    return abs_utf8;
}

static bool np_native_diag_snippet(const std::string& line) {
    size_t i = 0, n = line.size();
    while (i < n && np_native_space((unsigned char)line[i])) i++;
    while (i < n && line[i] >= '0' && line[i] <= '9') i++;
    while (i < n && np_native_space((unsigned char)line[i])) i++;
    return i < n && line[i] == '|';
}

static bool np_native_diag_context_file(const std::string& line) {
    size_t pos = 0;
    while (true) {
        size_t colon = line.find(':', pos);
        if (colon == std::string::npos) return false;
        std::string tail = np_native_trim(line.substr(colon + 1));
        if ((tail.rfind("In ", 0) == 0 || tail.rfind("At ", 0) == 0) && tail.size() > 3) return true;
        pos = colon + 1;
    }
}

static bool np_native_diag_context_line(const std::string& stripped) {
    static const char* prefixes[] = {
        "In file included from ", "from ", "In function ", "In member function ",
        "In instantiation of "
    };
    for (const char* prefix : prefixes) {
        size_t len = strlen(prefix);
        if (stripped.size() > len && stripped.compare(0, len, prefix) == 0) return true;
    }
    return stripped == "At global scope:" || stripped == "At top level:";
}

static bool np_native_starts_word_boundary(const std::string& s, const std::string& prefix) {
    if (s.size() < prefix.size()) return false;
    if (s.compare(0, prefix.size(), prefix) != 0) return false;
    if (s.size() == prefix.size()) return true;
    unsigned char c = (unsigned char)s[prefix.size()];
    return !(std::isalnum(c) || c == '_');
}

EXPORT char* np_parse_diagnostics(const char* text, const char* base_dir, int* out_len) {
    std::string raw = text ? std::string(text) : std::string();
    std::string base = base_dir ? std::string(base_dir) : std::string();
    std::string clean = np_native_strip_ansi(raw);
    std::vector<std::string> lines;
    size_t start = 0, i = 0, n = clean.size();
    while (i <= n) {
        if (i == n || clean[i] == '\n' || clean[i] == '\r') {
            lines.push_back(clean.substr(start, i - start));
            if (i < n && clean[i] == '\r' && i + 1 < n && clean[i + 1] == '\n') i++;
            start = i + 1;
        }
        i++;
    }
    std::string json = "[";
    bool first = true;
    for (const std::string& rawline : lines) {
        std::string line = np_native_rtrim(rawline);
        std::string stripped = np_native_trim(line);
        if (stripped.empty()) continue;
        std::string file, level, msg;
        long long src_line = 0, src_col = 0;
        bool has_col = false;
        if (np_native_parse_diag_line(line, file, src_line, has_col, src_col, level, msg)) {
            std::string abs_path = np_native_norm_path(file, base);
            std::string disp_file = np_native_display_path(abs_path, base);
            std::string tag, label;
            if (level == "error" || level == "fatal error") { tag = "diag_error"; label = "Error"; }
            else if (level == "warning") { tag = "diag_warning"; label = "Warning"; }
            else { tag = "diag_note"; label = "Note"; }
            std::string message = "[" + label + "] " + np_native_trim(msg);
            if (!first) json += ",";
            first = false;
            json += "{\"message\":\"" + np_json_escape(message) +
                    "\",\"tag\":\"" + tag +
                    "\",\"line\":\"" + std::to_string(src_line) +
                    "\",\"col\":\"" + (has_col ? std::to_string(src_col) : std::string()) +
                    "\",\"file\":\"" + np_json_escape(disp_file) +
                    "\",\"abs_path\":\"" + np_json_escape(abs_path) +
                    "\",\"src_line\":" + std::to_string(src_line) +
                    ",\"src_col\":" + std::to_string(src_col) + "}";
            continue;
        }
        if (np_native_diag_snippet(line)) continue;
        bool special_only = !stripped.empty();
        for (char c : stripped) {
            if (c != '|' && c != '^' && c != '~' && c != ';' && c != ' ' && c != '\t') { special_only = false; break; }
        }
        if (special_only) continue;
        if (np_native_diag_context_file(line) || np_native_diag_context_line(stripped)) continue;
        if (np_native_starts_word_boundary(stripped, "In file included from") ||
            np_native_starts_word_boundary(stripped, "from")) continue;
        if (stripped == "compilation terminated.") continue;
        std::string lower = np_native_lower(stripped);
        if (lower.find("error") != std::string::npos ||
            lower.find("undefined reference") != std::string::npos ||
            lower.find("ld returned") != std::string::npos ||
            lower.find("cannot find") != std::string::npos ||
            lower.find("no such file") != std::string::npos) {
            if (!first) json += ",";
            first = false;
            json += "{\"message\":\"" + np_json_escape(stripped) +
                    "\",\"tag\":\"diag_error\",\"line\":\"\",\"col\":\"\",\"file\":\"\",\"abs_path\":\"\",\"src_line\":0,\"src_col\":0}";
        }
    }
    json += "]";
    return dup_string(json, out_len);
}

static bool np_native_ident_start(unsigned char c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_';
}

static bool np_native_ident_char(unsigned char c) {
    return np_native_ident_start(c) || (c >= '0' && c <= '9') || c >= 0x80;
}

static bool np_native_path_at_end(const std::string& s, std::string& compact) {
    size_t n = s.size();
    while (n > 0 && np_native_space((unsigned char)s[n - 1])) n--;
    for (size_t i = 0; i < n; i++) {
        if (!np_native_ident_start((unsigned char)s[i])) continue;
        size_t p = i + 1;
        while (p < n && np_native_ident_char((unsigned char)s[p])) p++;
        std::string cand(s, i, p - i);
        while (true) {
            size_t q = p;
            while (q < n && np_native_space((unsigned char)s[q])) q++;
            size_t seplen = 0;
            if (q + 1 < n && ((s[q] == ':' && s[q + 1] == ':') || (s[q] == '-' && s[q + 1] == '>'))) seplen = 2;
            else if (q < n && s[q] == '.') seplen = 1;
            else break;
            size_t r = q + seplen;
            while (r < n && np_native_space((unsigned char)s[r])) r++;
            if (r >= n || !np_native_ident_start((unsigned char)s[r])) break;
            cand.append(s, q, seplen);
            size_t id_start = r;
            p = r + 1;
            while (p < n && np_native_ident_char((unsigned char)s[p])) p++;
            cand.append(s, id_start, p - id_start);
        }
        size_t tail = p;
        while (tail < n && np_native_space((unsigned char)s[tail])) tail++;
        if (tail == n) {
            compact = cand;
            return true;
        }
    }
    return false;
}

EXPORT char* np_call_context(const char* before, int* out_arg_index) {
    if (out_arg_index) *out_arg_index = 0;
    if (!before) return nullptr;
    std::string s(before);
    struct Frame { size_t open_pos; int arg; };
    std::vector<Frame> stack;
    char quote = 0;
    bool esc = false;
    for (size_t i = 0; i < s.size(); i++) {
        char ch = s[i];
        if (quote) {
            if (esc) esc = false;
            else if (ch == '\\') esc = true;
            else if (ch == quote) quote = 0;
            continue;
        }
        if (ch == '"' || ch == '\'' || ch == '`') quote = ch;
        else if (ch == '(') stack.push_back({i, 0});
        else if (ch == ',') { if (!stack.empty()) stack.back().arg++; }
        else if (ch == ')') { if (!stack.empty()) stack.pop_back(); }
    }
    if (stack.empty()) return nullptr;
    std::string prefix = s.substr(0, stack.back().open_pos);
    std::string callee;
    if (!np_native_path_at_end(prefix, callee)) return nullptr;
    if (out_arg_index) *out_arg_index = stack.back().arg;
    return dup_string(callee, nullptr);
}

EXPORT char* np_word_path_before(const char* before) {
    if (!before) return nullptr;
    std::string out;
    if (!np_native_path_at_end(std::string(before), out)) return nullptr;
    return dup_string(out, nullptr);
}

EXPORT char* np_identifier_prefix_before(const char* before) {
    if (!before) return dup_string("", nullptr);
    std::string s(before);
    size_t p = s.size();
    while (p > 0) {
        unsigned char c = (unsigned char)s[p - 1];
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
            (c >= '0' && c <= '9') || c == '_' || c >= 0x80) p--;
        else break;
    }
    return dup_string(s.substr(p), nullptr);
}

static bool np_native_path_delim(unsigned char c) {
    if (np_native_space(c)) return true;
    switch (c) {
        case ',': case ';': case '=': case '<': case '>':
        case '(': case ')': case '[': case ']': case '{': case '}':
        case '"': case '\'': case '`':
            return true;
        default:
            return false;
    }
}

EXPORT char* np_path_token_before(const char* before) {
    if (!before) return dup_string("", nullptr);
    std::string s(before);
    size_t nl = s.rfind('\n');
    if (nl != std::string::npos) s = s.substr(nl + 1);
    if (s.empty()) return dup_string("", nullptr);
    char quote = 0;
    int quote_pos = -1;
    for (size_t i = 0; i < s.size(); i++) {
        char ch = s[i];
        if ((ch == '"' || ch == '\'' || ch == '`') && (i == 0 || s[i - 1] != '\\')) {
            if (!quote) { quote = ch; quote_pos = (int)i; }
            else if (ch == quote) { quote = 0; quote_pos = -1; }
        }
    }
    if (quote && quote_pos >= 0) return dup_string(s.substr((size_t)quote_pos + 1), nullptr);
    size_t cut = 0;
    for (size_t i = s.size(); i > 0; i--) {
        unsigned char ch = (unsigned char)s[i - 1];
        if (np_native_path_delim(ch)) { cut = i; break; }
    }
    return dup_string(s.substr(cut), nullptr);
}

static size_t np_native_utf8_count(const std::string& s) {
    size_t c = 0;
    for (unsigned char ch : s) if ((ch & 0xC0) != 0x80) c++;
    return c;
}

EXPORT int np_is_path_token(const char* token) {
    if (!token || !*token) return 0;
    std::string t(token);
    if (np_native_utf8_count(t) > 300) return 0;
    if (t.find("://") != std::string::npos) return 0;
    if (t.find('\\') != std::string::npos || t.find('/') != std::string::npos) return 1;
    if (t.size() >= 2 && ((t[0] >= 'A' && t[0] <= 'Z') || (t[0] >= 'a' && t[0] <= 'z')) && t[1] == ':') return 1;
    return 0;
}

static fs::path np_native_abs_input_dir(const std::string& norm_dir, const std::string& base_dir) {
    fs::path dir = np_folder_from_utf8(norm_dir);
    if (!dir.is_absolute()) {
        if (!norm_dir.empty() && (norm_dir[0] == '\\' || norm_dir[0] == '/')) {
            std::error_code ec;
            fs::path root = fs::current_path(ec).root_path();
            dir = root / dir.relative_path();
            return dir;
        }
        fs::path base = base_dir.empty() ? fs::current_path() : np_folder_from_utf8(base_dir);
        dir = base / dir;
    }
    return dir;
}

struct NpPathCandidate {
    bool is_dir;
    std::string name;
};

EXPORT char* np_path_complete(const char* token, const char* base_dir, int max_results, int* out_len) {
    if (out_len) *out_len = 0;
    if (!token || !np_is_path_token(token)) return dup_string("[]", out_len);
    std::string tok(token);
    size_t slash = tok.rfind('\\');
    size_t fslash = tok.rfind('/');
    if (fslash != std::string::npos && (slash == std::string::npos || fslash > slash)) slash = fslash;
    if (slash == std::string::npos) return dup_string("[]", out_len);
    std::string raw_dir = tok.substr(0, slash + 1);
    std::string prefix = tok.substr(slash + 1);
    char sep = '\\';
    if (raw_dir.find('\\') != std::string::npos) sep = '\\';
    else if (raw_dir.find('/') != std::string::npos) sep = '/';
    std::string norm_dir = raw_dir;
    for (char& c : norm_dir) {
        if (c == '\\' || c == '/') c = sep;
    }
    if (!norm_dir.empty() && norm_dir[0] == '~' &&
        (norm_dir.size() == 1 || norm_dir[1] == sep)) {
        const char* home = std::getenv("USERPROFILE");
        if (!home) home = std::getenv("HOME");
        if (home && *home) {
            std::string hs(home);
            for (char& c : hs) if (c == '\\' || c == '/') c = sep;
            norm_dir = hs + (norm_dir.size() > 1 ? norm_dir.substr(1) : std::string());
        }
    }
    fs::path dir = np_native_abs_input_dir(norm_dir, base_dir ? std::string(base_dir) : std::string());
    std::error_code ec;
    if (!fs::is_directory(dir, ec)) return dup_string("[]", out_len);
    bool case_insensitive = true;
    std::string low_prefix = np_native_lower(prefix);
    std::vector<NpPathCandidate> entries;
    fs::directory_iterator it(dir, fs::directory_options::skip_permission_denied, ec);
    fs::directory_iterator end;
    if (ec) return dup_string("[]", out_len);
    for (; it != end; it.increment(ec)) {
        if (ec) { ec.clear(); continue; }
        const fs::directory_entry& de = *it;
        std::string name = np_folder_to_utf8(de.path().filename());
        if (name.empty()) continue;
        if (!prefix.empty()) {
            std::string low_name = np_native_lower(name);
            if (case_insensitive) {
                if (low_name.size() < low_prefix.size() || low_name.compare(0, low_prefix.size(), low_prefix) != 0) continue;
            } else {
                if (name.size() < prefix.size() || name.compare(0, prefix.size(), prefix) != 0) continue;
            }
        }
        entries.push_back({np_folder_is_directory(de), name});
    }
    std::sort(entries.begin(), entries.end(), [](const NpPathCandidate& a, const NpPathCandidate& b) {
        if (a.is_dir != b.is_dir) return a.is_dir > b.is_dir;
        std::string la = np_native_lower(a.name);
        std::string lb = np_native_lower(b.name);
        if (la != lb) return la < lb;
        return a.name < b.name;
    });
    int limit = max_results > 0 ? max_results : 80;
    std::string json = "[";
    int count = 0;
    for (const NpPathCandidate& e : entries) {
        if (count >= limit) break;
        std::string cand = norm_dir + e.name + (e.is_dir ? std::string(1, sep) : std::string());
        if (tok.find('/') != std::string::npos && tok.find('\\') == std::string::npos) {
            for (char& c : cand) if (c == '\\') c = '/';
        }
        if (count) json += ",";
        json += "\"" + np_json_escape(cand) + "\"";
        count++;
    }
    json += "]";
    return dup_string(json, out_len);
}

EXPORT char* np_split_args(const char* text, int* out_len) {
    std::string raw = text ? std::string(text) : std::string();
    raw = np_native_trim(raw);
    if (raw.empty()) return dup_string("[]", out_len);
    std::vector<std::string> tokens;
    std::string cur;
    char quote = 0;
    bool in_token = false;
    for (char c : raw) {
        if (quote) {
            cur.push_back(c);
            if (c == quote) quote = 0;
            in_token = true;
        } else if (c == '"' || c == '\'') {
            quote = c;
            cur.push_back(c);
            in_token = true;
        } else if (np_native_space((unsigned char)c)) {
            if (in_token) {
                tokens.push_back(cur);
                cur.clear();
                in_token = false;
            }
        } else {
            cur.push_back(c);
            in_token = true;
        }
    }
    if (quote) {
        tokens.clear();
        cur.clear();
        in_token = false;
        for (char c : raw) {
            if (np_native_space((unsigned char)c)) {
                if (in_token) {
                    tokens.push_back(cur);
                    cur.clear();
                    in_token = false;
                }
            } else {
                cur.push_back(c);
                in_token = true;
            }
        }
    }
    if (in_token && !cur.empty()) tokens.push_back(cur);
    std::string json = "[";
    bool first = true;
    for (std::string tok : tokens) {
        if (tok.size() >= 2 && tok.front() == tok.back() &&
            (tok.front() == '"' || tok.front() == '\'')) {
            tok = tok.substr(1, tok.size() - 2);
        }
        if (tok.empty()) continue;
        if (!first) json += ",";
        first = false;
        json += "\"" + np_json_escape(tok) + "\"";
    }
    json += "]";
    return dup_string(json, out_len);
}

EXPORT char* np_toggle_comment_prefix(const char* text, const char* prefix, int* out_len) {
    std::string src = text ? std::string(text) : std::string();
    std::string pre = prefix ? std::string(prefix) : std::string();
    if (src.empty() || pre.empty()) return dup_string(src, out_len);
    std::vector<std::string> lines;
    size_t start = 0;
    while (true) {
        size_t nl = src.find('\n', start);
        if (nl == std::string::npos) {
            lines.push_back(src.substr(start));
            break;
        }
        lines.push_back(src.substr(start, nl - start));
        start = nl + 1;
    }
    struct LineInfo { size_t indent; bool blank; std::string rest; };
    std::vector<LineInfo> info;
    bool any_nonblank = false;
    bool all_commented = true;
    size_t min_indent = std::string::npos;
    for (const std::string& ln : lines) {
        std::string body = np_native_trim(ln);
        bool blank = body.empty();
        size_t i = 0;
        while (i < ln.size() && (ln[i] == ' ' || ln[i] == '\t')) i++;
        LineInfo li;
        li.blank = blank;
        li.indent = i;
        li.rest = ln.substr(i);
        if (!blank) {
            any_nonblank = true;
            if (min_indent == std::string::npos || i < min_indent) min_indent = i;
            if (li.rest.compare(0, pre.size(), pre) != 0) all_commented = false;
        }
        info.push_back(li);
    }
    if (!any_nonblank) return dup_string(src, out_len);
    std::string out;
    for (size_t idx = 0; idx < lines.size(); idx++) {
        if (idx) out.push_back('\n');
        const std::string& ln = lines[idx];
        const LineInfo& li = info[idx];
        if (li.blank) {
            out += ln;
            continue;
        }
        if (all_commented) {
            if (li.rest.compare(0, pre.size(), pre) == 0) {
                std::string rest = li.rest.substr(pre.size());
                if (!rest.empty() && rest[0] == ' ') rest.erase(0, 1);
                out.append(ln, 0, li.indent);
                out += rest;
            } else {
                out += ln;
            }
        } else {
            size_t ind = min_indent == std::string::npos ? 0 : min_indent;
            out.append(ln, 0, ind);
            out += pre;
            out.push_back(' ');
            out.append(ln, ind, std::string::npos);
        }
    }
    return dup_string(out, out_len);
}

EXPORT char* np_toggle_block_markers(const char* text, const char* start_marker, const char* end_marker, int* out_len) {
    std::string src = text ? std::string(text) : std::string();
    std::string sm = start_marker ? std::string(start_marker) : std::string();
    std::string em = end_marker ? std::string(end_marker) : std::string();
    if (src.empty() || sm.empty() || em.empty()) return dup_string(src, out_len);
    size_t lead = 0, end = src.size();
    while (lead < end && np_native_space((unsigned char)src[lead])) lead++;
    while (end > lead && np_native_space((unsigned char)src[end - 1])) end--;
    std::string core = src.substr(lead, end - lead);
    std::string new_core;
    if (core.size() >= sm.size() + em.size() &&
        core.compare(0, sm.size(), sm) == 0 &&
        core.compare(core.size() - em.size(), em.size(), em) == 0) {
        std::string inner = core.substr(sm.size(), core.size() - sm.size() - em.size());
        if (inner.size() >= 2 && inner.front() == ' ' && inner.back() == ' ') {
            inner = inner.substr(1, inner.size() - 2);
        }
        new_core = inner;
    } else {
        new_core = sm + " " + core + " " + em;
    }
    std::string out = src.substr(0, lead) + new_core + src.substr(end);
    return dup_string(out, out_len);
}

EXPORT char* np_comment_markers(const char* lang, int* out_len) {
    if (out_len) *out_len = 0;
    std::string l = lang ? std::string(lang) : std::string();
    for (char& ch : l) {
        if (ch >= 'A' && ch <= 'Z') ch = (char)(ch - 'A' + 'a');
    }
    const char* line = nullptr;
    const char* block_start = nullptr;
    const char* block_end = nullptr;
    if (l == "cpp" || l == "c" || l == "java" || l == "javascript" || l == "typescript" ||
        l == "csharp" || l == "go" || l == "rust" || l == "swift" || l == "kotlin" ||
        l == "scala" || l == "groovy" || l == "php") {
        line = "//"; block_start = "/*"; block_end = "*/";
    } else if (l == "sql") {
        line = "--"; block_start = "/*"; block_end = "*/";
    } else if (l == "lua") {
        line = "--"; block_start = "--[["; block_end = "]]";
    } else if (l == "python" || l == "ruby" || l == "perl" || l == "r" || l == "bash" ||
               l == "powershell" || l == "yaml" || l == "toml" || l == "ini") {
        line = "#";
    } else if (l == "batch") {
        line = "REM";
    } else if (l == "html" || l == "xml" || l == "markdown") {
        block_start = "<!--"; block_end = "-->";
    } else if (l == "css") {
        block_start = "/*"; block_end = "*/";
    } else {
        return nullptr;
    }
    std::string out = "{\"line\":";
    out += line ? "\"" + std::string(line) + "\"" : "null";
    out += ",\"block_start\":";
    out += block_start ? "\"" + std::string(block_start) + "\"" : "null";
    out += ",\"block_end\":";
    out += block_end ? "\"" + std::string(block_end) + "\"" : "null";
    out += "}";
    return dup_string(out, out_len);
}

static NpJsonValue* npj_new(NpJsonValue::Type t) {
    NpJsonValue* v = new NpJsonValue();
    v->type = t;
    return v;
}

static NpJsonValue* npj_clone(const NpJsonValue& src) {
    NpJsonValue* v = new NpJsonValue();
    v->type = src.type;
    v->b = src.b;
    v->is_int = src.is_int;
    v->i64 = src.i64;
    v->num = src.num;
    v->str = src.str;
    v->arr.reserve(src.arr.size());
    for (const auto& it : src.arr) {
        NpJsonValue* c = npj_clone(it);
        v->arr.push_back(std::move(*c));
        delete c;
    }
    v->keys = src.keys;
    for (const auto& k : src.keys) {
        auto it = src.obj.find(k);
        if (it != src.obj.end()) {
            NpJsonValue* c = npj_clone(it->second);
            v->obj[k] = std::move(*c);
            delete c;
        }
    }
    return v;
}

static void npj_obj_set(NpJsonValue& obj, const std::string& key, NpJsonValue val) {
    if (!obj.obj.count(key)) obj.keys.push_back(key);
    obj.obj[key] = std::move(val);
}

static void npj_obj_set_ptr(NpJsonValue& obj, const std::string& key, const NpJsonValue* val) {
    if (!val) return;
    if (!obj.obj.count(key)) obj.keys.push_back(key);
    obj.obj[key] = *npj_clone(*val);
}

static const NpJsonValue* npj_obj_get(const NpJsonValue* obj, const char* key) {
    if (!obj || obj->type != NpJsonValue::J_OBJ) return nullptr;
    auto it = obj->obj.find(key);
    return it == obj->obj.end() ? nullptr : &it->second;
}

static std::string npj_to_str(const NpJsonValue* v) {
    if (!v) return "";
    if (v->type == NpJsonValue::J_STR) return v->str;
    if (v->type == NpJsonValue::J_BOOL) return v->b ? "True" : "False";
    if (v->type == NpJsonValue::J_NULL) return "None";
    if (v->type == NpJsonValue::J_NUM) {
        if (v->is_int) return std::to_string(v->i64);
        char buf[64];
        snprintf(buf, sizeof(buf), "%.17g", v->num);
        return buf;
    }
    return "";
}

static bool npj_truthy(const NpJsonValue* v) {
    if (!v) return false;
    if (v->type == NpJsonValue::J_NULL) return false;
    if (v->type == NpJsonValue::J_BOOL) return v->b;
    if (v->type == NpJsonValue::J_NUM) return v->is_int ? v->i64 != 0 : v->num != 0.0;
    if (v->type == NpJsonValue::J_STR) return !v->str.empty();
    if (v->type == NpJsonValue::J_ARR) return !v->arr.empty();
    if (v->type == NpJsonValue::J_OBJ) return !v->keys.empty();
    return false;
}

static std::string npj_ascii_lower(std::string s) {
    for (char& c : s) if (c >= 'A' && c <= 'Z') c = (char)(c - 'A' + 'a');
    return s;
}

static std::string npj_trim(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && (unsigned char)s[a] <= ' ') a++;
    while (b > a && (unsigned char)s[b - 1] <= ' ') b--;
    return s.substr(a, b - a);
}

static void npj_escape_into(const std::string& s, std::string& out) {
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
                    snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else out.push_back((char)c);
        }
    }
}

static void npj_indent(std::string& out, int indent, int depth) {
    if (indent >= 0) {
        out.push_back('\n');
        out.append((size_t)depth * (size_t)indent, ' ');
    }
}

static void npj_dump_into(const NpJsonValue& v, std::string& out, int indent, int depth) {
    switch (v.type) {
        case NpJsonValue::J_NULL: out += "null"; break;
        case NpJsonValue::J_BOOL: out += v.b ? "true" : "false"; break;
        case NpJsonValue::J_NUM:
            if (v.is_int) out += std::to_string(v.i64);
            else if (!std::isfinite(v.num)) out += "null";
            else {
                char buf[64];
                snprintf(buf, sizeof(buf), "%.17g", v.num);
                std::string ns = buf;
                if (ns.find_first_of(".eE") == std::string::npos) ns += ".0";
                out += ns;
            }
            break;
        case NpJsonValue::J_STR:
            out.push_back('"');
            npj_escape_into(v.str, out);
            out.push_back('"');
            break;
        case NpJsonValue::J_ARR: {
            if (v.arr.empty()) { out += "[]"; break; }
            out.push_back('[');
            for (size_t i = 0; i < v.arr.size(); i++) {
                if (i) out.push_back(',');
                npj_indent(out, indent, depth + 1);
                npj_dump_into(v.arr[i], out, indent, depth + 1);
            }
            npj_indent(out, indent, depth);
            out.push_back(']');
            break;
        }
        case NpJsonValue::J_OBJ: {
            if (v.keys.empty()) { out += "{}"; break; }
            out.push_back('{');
            bool first = true;
            for (const auto& k : v.keys) {
                auto it = v.obj.find(k);
                if (it == v.obj.end()) continue;
                if (!first) out.push_back(',');
                first = false;
                npj_indent(out, indent, depth + 1);
                out.push_back('"');
                npj_escape_into(k, out);
                out.push_back('"');
                out.push_back(':');
                if (indent >= 0) out.push_back(' ');
                npj_dump_into(it->second, out, indent, depth + 1);
            }
            npj_indent(out, indent, depth);
            out.push_back('}');
            break;
        }
    }
}

static std::string npj_dump(const NpJsonValue& v, int indent) {
    std::string out;
    npj_dump_into(v, out, indent, 0);
    return out;
}

static bool npj_parse_doc(const std::string& text, NpJsonValue& out) {
    size_t i = 0;
    if (text.size() >= 3 && (unsigned char)text[0] == 0xEF &&
        (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) i = 3;
    if (!np_json_parse_value(text, i, out)) return false;
    np_json_skip_ws(text, i);
    return i == text.size();
}

EXPORT void* np_json_parse(const char* text, int len, int* ok) {
    if (ok) *ok = 0;
    if (!text || len < 0) return nullptr;
    std::string src(text, (size_t)len);
    NpJsonValue* v = new NpJsonValue();
    if (!npj_parse_doc(src, *v)) {
        delete v;
        return nullptr;
    }
    if (ok) *ok = 1;
    return v;
}

EXPORT void* np_json_new_null() { return npj_new(NpJsonValue::J_NULL); }

EXPORT void* np_json_new_bool(int value) {
    NpJsonValue* v = npj_new(NpJsonValue::J_BOOL);
    v->b = value != 0;
    return v;
}

EXPORT void* np_json_new_int(long long value) {
    NpJsonValue* v = npj_new(NpJsonValue::J_NUM);
    v->is_int = true;
    v->i64 = value;
    v->num = (double)value;
    return v;
}

EXPORT void* np_json_new_double(double value) {
    NpJsonValue* v = npj_new(NpJsonValue::J_NUM);
    v->num = value;
    return v;
}

EXPORT void* np_json_new_string(const char* s, int len) {
    NpJsonValue* v = npj_new(NpJsonValue::J_STR);
    if (s && len > 0) v->str.assign(s, (size_t)len);
    return v;
}

EXPORT void* np_json_new_array() { return npj_new(NpJsonValue::J_ARR); }
EXPORT void* np_json_new_object() { return npj_new(NpJsonValue::J_OBJ); }

EXPORT void np_json_destroy(void* handle) {
    delete (NpJsonValue*)handle;
}

EXPORT void* np_json_clone(void* handle) {
    if (!handle) return nullptr;
    return npj_clone(*(NpJsonValue*)handle);
}

EXPORT char* np_json_dump(void* handle, int indent, int* out_len) {
    if (!handle) return dup_string("", out_len);
    return dup_string(npj_dump(*(NpJsonValue*)handle, indent), out_len);
}

EXPORT int np_json_type(void* handle) {
    if (!handle) return -1;
    return (int)((NpJsonValue*)handle)->type;
}

EXPORT int np_json_bool(void* handle) {
    if (!handle) return 0;
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type == NpJsonValue::J_BOOL) return v->b ? 1 : 0;
    if (v->type == NpJsonValue::J_NUM) return (v->is_int ? v->i64 != 0 : v->num != 0.0) ? 1 : 0;
    if (v->type == NpJsonValue::J_STR && !v->str.empty()) return 1;
    return 0;
}

EXPORT long long np_json_int(void* handle) {
    if (!handle) return 0;
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type != NpJsonValue::J_NUM) return 0;
    return v->is_int ? v->i64 : (long long)v->num;
}

EXPORT double np_json_number(void* handle) {
    if (!handle) return 0.0;
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type != NpJsonValue::J_NUM) return 0.0;
    return v->is_int ? (double)v->i64 : v->num;
}

EXPORT int np_json_is_int(void* handle) {
    if (!handle) return 0;
    NpJsonValue* v = (NpJsonValue*)handle;
    return (v->type == NpJsonValue::J_NUM && v->is_int) ? 1 : 0;
}

EXPORT char* np_json_get_string(void* handle, int* out_len) {
    if (!handle) return dup_string("", out_len);
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type != NpJsonValue::J_STR) return dup_string("", out_len);
    return dup_string(v->str, out_len);
}

EXPORT int np_json_len(void* handle) {
    if (!handle) return -1;
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type == NpJsonValue::J_ARR) return (int)v->arr.size();
    if (v->type == NpJsonValue::J_OBJ) return (int)v->keys.size();
    return -1;
}

EXPORT const char* np_json_key_at(void* handle, int index) {
    if (!handle) return nullptr;
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type != NpJsonValue::J_OBJ || index < 0 || (size_t)index >= v->keys.size()) return nullptr;
    return v->keys[(size_t)index].c_str();
}

EXPORT void* np_json_child_at(void* handle, int index) {
    if (!handle) return nullptr;
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type == NpJsonValue::J_ARR) {
        if (index < 0 || (size_t)index >= v->arr.size()) return nullptr;
        return &v->arr[(size_t)index];
    }
    if (v->type == NpJsonValue::J_OBJ) {
        if (index < 0 || (size_t)index >= v->keys.size()) return nullptr;
        auto it = v->obj.find(v->keys[(size_t)index]);
        return it == v->obj.end() ? nullptr : &it->second;
    }
    return nullptr;
}

EXPORT void* np_json_get(void* handle, const char* key) {
    if (!handle || !key) return nullptr;
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type != NpJsonValue::J_OBJ) return nullptr;
    auto it = v->obj.find(key);
    return it == v->obj.end() ? nullptr : &it->second;
}

EXPORT int np_json_set(void* handle, const char* key, void* child) {
    if (!handle || !key || !child) return 0;
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type != NpJsonValue::J_OBJ) return 0;
    NpJsonValue* c = (NpJsonValue*)child;
    if (!v->obj.count(key)) v->keys.push_back(key);
    v->obj[std::string(key)] = std::move(*c);
    delete c;
    return 1;
}

EXPORT int np_json_push(void* handle, void* child) {
    if (!handle || !child) return 0;
    NpJsonValue* v = (NpJsonValue*)handle;
    if (v->type != NpJsonValue::J_ARR) return 0;
    NpJsonValue* c = (NpJsonValue*)child;
    v->arr.push_back(std::move(*c));
    delete c;
    return 1;
}

static bool npj_read_file_bytes(const std::string& path, std::string& out) {
    try {
        fs::path p = fs::u8path(path);
        if (!fs::is_regular_file(p)) return false;
        std::ifstream f(p, std::ios::binary | std::ios::ate);
        if (!f) return false;
        std::streamsize size = f.tellg();
        if (size < 0) return false;
        f.seekg(0, std::ios::beg);
        out.resize((size_t)size);
        if (size > 0 && !f.read(&out[0], size)) return false;
        return true;
    } catch (...) {
        return false;
    }
}

static bool npj_write_atomic_bytes(const std::string& path, const std::string& data) {
    try {
        fs::path p = fs::u8path(path);
        if (p.has_parent_path()) {
            std::error_code ec;
            fs::create_directories(p.parent_path(), ec);
        }
        static volatile LONG64 tmp_counter = 0;
        LONG64 c = InterlockedIncrement64(&tmp_counter);
        std::wstring tmp = p.wstring() + L".tmp." + std::to_wstring((unsigned long long)GetCurrentProcessId()) + L"." + std::to_wstring((unsigned long long)c);
        {
            std::ofstream f(fs::path(tmp), std::ios::binary | std::ios::trunc);
            if (!f) return false;
            if (!data.empty()) f.write(data.data(), (std::streamsize)data.size());
            if (!f) { f.close(); DeleteFileW(tmp.c_str()); return false; }
        }
        if (!MoveFileExW(tmp.c_str(), p.wstring().c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
            DeleteFileW(tmp.c_str());
            return false;
        }
        return true;
    } catch (...) {
        return false;
    }
}

EXPORT char* np_fs_read_all(const char* path, int* out_len) {
    if (out_len) *out_len = 0;
    if (!path) return nullptr;
    std::string data;
    if (!npj_read_file_bytes(path, data)) return nullptr;
    return dup_string(data, out_len);
}

EXPORT int np_fs_write_atomic(const char* path, const char* data, int len) {
    if (!path || len < 0) return 0;
    std::string bytes;
    if (data && len > 0) bytes.assign(data, (size_t)len);
    return npj_write_atomic_bytes(path, bytes) ? 1 : 0;
}

EXPORT int np_fs_write_json_atomic(const char* path, void* doc, int indent) {
    if (!path || !doc) return 0;
    std::string text = npj_dump(*(NpJsonValue*)doc, indent);
    return npj_write_atomic_bytes(path, text) ? 1 : 0;
}

EXPORT int np_fs_mkdirs(const char* path) {
    if (!path) return 0;
    try {
        std::error_code ec;
        fs::create_directories(fs::u8path(path), ec);
        return ec ? 0 : 1;
    } catch (...) { return 0; }
}

EXPORT void* np_json_load_file(const char* path, int* ok) {
    if (ok) *ok = 0;
    if (!path) return nullptr;
    std::string data;
    if (!npj_read_file_bytes(path, data)) return nullptr;
    NpJsonValue* root = new NpJsonValue();
    if (!npj_parse_doc(data, *root)) {
        delete root;
        return nullptr;
    }
    if (ok) *ok = 1;
    return root;
}

EXPORT void* np_config_load(const char* path, void* defaults_doc, int* loaded) {
    if (loaded) *loaded = 0;
    if (!defaults_doc) return nullptr;
    NpJsonValue* def = (NpJsonValue*)defaults_doc;
    if (def->type != NpJsonValue::J_OBJ) return nullptr;
    std::string data;
    if (path && npj_read_file_bytes(path, data)) {
        NpJsonValue* root = new NpJsonValue();
        if (npj_parse_doc(data, *root) && root->type == NpJsonValue::J_OBJ) {
            for (const auto& k : def->keys) {
                if (!root->obj.count(k)) {
                    auto it = def->obj.find(k);
                    if (it != def->obj.end()) npj_obj_set_ptr(*root, k, &it->second);
                }
            }
            if (loaded) *loaded = 1;
            return root;
        }
        delete root;
    }
    return npj_clone(*def);
}

EXPORT int np_config_save(const char* path, void* doc) {
    if (!path || !doc) return 0;
    std::string text = npj_dump(*(NpJsonValue*)doc, 2);
    return npj_write_atomic_bytes(path, text) ? 1 : 0;
}

static const char* NPJ_NAMED_COLORS[] = {
    "aliceblue","antiquewhite","aqua","aquamarine","azure","beige","bisque","black","blanchedalmond",
    "blue","blueviolet","brown","burlywood","cadetblue","chartreuse","chocolate","coral",
    "cornflowerblue","cornsilk","crimson","cyan","darkblue","darkcyan","darkgoldenrod","darkgray",
    "darkgreen","darkgrey","darkkhaki","darkmagenta","darkolivegreen","darkorange","darkorchid",
    "darkred","darksalmon","darkseagreen","darkslateblue","darkslategray","darkslategrey",
    "darkturquoise","darkviolet","deeppink","deepskyblue","dimgray","dimgrey","dodgerblue",
    "firebrick","floralwhite","forestgreen","fuchsia","gainsboro","ghostwhite","gold","goldenrod",
    "gray","green","greenyellow","grey","honeydew","hotpink","indianred","indigo","ivory","khaki",
    "lavender","lavenderblush","lawngreen","lemonchiffon","lightblue","lightcoral","lightcyan",
    "lightgoldenrodyellow","lightgray","lightgreen","lightgrey","lightpink","lightsalmon",
    "lightseagreen","lightskyblue","lightslategray","lightslategrey","lightsteelblue",
    "lightyellow","lime","limegreen","linen","magenta","maroon","mediumaquamarine","mediumblue",
    "mediumorchid","mediumpurple","mediumseagreen","mediumslateblue","mediumspringgreen",
    "mediumturquoise","mediumvioletred","midnightblue","mintcream","mistyrose","moccasin",
    "navajowhite","navy","oldlace","olive","olivedrab","orange","orangered","orchid",
    "palegoldenrod","palegreen","paleturquoise","palevioletred","papayawhip","peachpuff","peru",
    "pink","plum","powderblue","purple","rebeccapurple","red","rosybrown","royalblue","saddlebrown",
    "salmon","sandybrown","seagreen","seashell","sienna","silver","skyblue","slateblue","slategray",
    "slategrey","snow","springgreen","steelblue","tan","teal","thistle","tomato","turquoise","violet",
    "wheat","white","whitesmoke","yellow","yellowgreen"
};

static bool npj_color_valid(const std::string& raw) {
    std::string v = npj_trim(raw);
    if (v.empty()) return false;
    if (v[0] == '#') {
        std::string h = v.substr(1);
        if (h.size() != 3 && h.size() != 4 && h.size() != 6 && h.size() != 8) return false;
        for (char c : h) {
            bool ok = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
            if (!ok) return false;
        }
        return true;
    }
    std::string name;
    for (char c : v) if (c != ' ') name.push_back(c);
    if (name.empty()) return false;
    unsigned char c0 = (unsigned char)name[0];
    if (!((c0 >= 'a' && c0 <= 'z') || (c0 >= 'A' && c0 <= 'Z'))) return false;
    std::string low = npj_ascii_lower(name);
    for (const char* n : NPJ_NAMED_COLORS) {
        if (low == n) return true;
    }
    if (low.rfind("gray", 0) == 0 || low.rfind("grey", 0) == 0) {
        std::string suf = low.substr(4);
        if (suf.empty()) return false;
        for (char c : suf) if (c < '0' || c > '9') return false;
        try {
            int n = std::stoi(suf);
            return n >= 0 && n <= 100;
        } catch (...) { return false; }
    }
    return false;
}

EXPORT int np_color_valid(const char* value) {
    if (!value) return 0;
    return npj_color_valid(std::string(value)) ? 1 : 0;
}

static NpJsonValue* npj_theme_parse_obj(const NpJsonValue& data, const std::string& base_dir,
                                        const std::unordered_set<std::string>& allowed) {
    if (data.type != NpJsonValue::J_OBJ) return nullptr;
    std::string base = "both";
    const NpJsonValue* vbase = npj_obj_get(&data, "base");
    if (vbase) {
        base = npj_ascii_lower(npj_to_str(vbase));
        if (base != "light" && base != "dark" && base != "both") base = "both";
    }
    NpJsonValue* theme = npj_new(NpJsonValue::J_OBJ);
    theme->keys = {"name", "mode", "light", "dark", "icon"};
    const NpJsonValue* vname = npj_obj_get(&data, "name");
    theme->obj["name"] = NpJsonValue();
    theme->obj["name"].type = NpJsonValue::J_STR;
    theme->obj["name"].str = vname ? npj_to_str(vname) : "Imported Theme";
    theme->obj["mode"] = NpJsonValue();
    theme->obj["mode"].type = NpJsonValue::J_STR;
    theme->obj["mode"].str = base;
    theme->obj["light"] = NpJsonValue();
    theme->obj["light"].type = NpJsonValue::J_OBJ;
    theme->obj["dark"] = NpJsonValue();
    theme->obj["dark"].type = NpJsonValue::J_OBJ;
    auto clean_colors = [&](const NpJsonValue* src) -> NpJsonValue* {
        NpJsonValue* out = npj_new(NpJsonValue::J_OBJ);
        if (!src || src->type != NpJsonValue::J_OBJ) return out;
        for (const auto& k : src->keys) {
            if (!allowed.count(k)) continue;
            auto it = src->obj.find(k);
            if (it == src->obj.end() || it->second.type != NpJsonValue::J_STR) continue;
            if (!npj_color_valid(it->second.str)) continue;
            NpJsonValue sv;
            sv.type = NpJsonValue::J_STR;
            sv.str = npj_trim(it->second.str);
            npj_obj_set(*out, k, std::move(sv));
        }
        return out;
    };
    auto merge_colors = [&](NpJsonValue& dst, const NpJsonValue* src) {
        NpJsonValue* cc = clean_colors(src);
        for (const auto& k : cc->keys) {
            auto it = cc->obj.find(k);
            if (it != cc->obj.end()) npj_obj_set(dst, k, it->second);
        }
        delete cc;
    };
    const NpJsonValue* colors = npj_obj_get(&data, "colors");
    if (colors && colors->type == NpJsonValue::J_OBJ) {
        if (base == "light") merge_colors(theme->obj["light"], colors);
        else if (base == "dark") merge_colors(theme->obj["dark"], colors);
        else {
            merge_colors(theme->obj["light"], colors);
            merge_colors(theme->obj["dark"], colors);
        }
    }
    const NpJsonValue* lsrc = npj_obj_get(&data, "light");
    if (lsrc && lsrc->type == NpJsonValue::J_OBJ) merge_colors(theme->obj["light"], lsrc);
    const NpJsonValue* dsrc = npj_obj_get(&data, "dark");
    if (dsrc && dsrc->type == NpJsonValue::J_OBJ) merge_colors(theme->obj["dark"], dsrc);
    NpJsonValue icon;
    icon.type = NpJsonValue::J_OBJ;
    icon.keys = {"file", "default", "light", "dark"};
    icon.obj["file"] = NpJsonValue();
    icon.obj["default"] = NpJsonValue();
    icon.obj["default"].type = NpJsonValue::J_OBJ;
    icon.obj["light"] = NpJsonValue();
    icon.obj["light"].type = NpJsonValue::J_OBJ;
    icon.obj["dark"] = NpJsonValue();
    icon.obj["dark"].type = NpJsonValue::J_OBJ;
    const NpJsonValue* icon_src = npj_obj_get(&data, "icon");
    if (icon_src && icon_src->type == NpJsonValue::J_OBJ) {
        const NpJsonValue* f = npj_obj_get(icon_src, "file");
        if (f && f->type == NpJsonValue::J_STR) {
            std::string p = npj_trim(f->str);
            if (!p.empty()) {
                try {
                    fs::path fp = fs::u8path(p);
                    if (!fp.is_absolute()) {
                        fp = (fs::u8path(base_dir) / fp).lexically_normal();
                        p = fp.u8string();
                    }
                } catch (...) {}
                icon.obj["file"].type = NpJsonValue::J_STR;
                icon.obj["file"].str = p;
            }
        }
        const char* color_keys[] = {"bg_color", "paper_color", "line_color"};
        for (const char* ck : color_keys) {
            const NpJsonValue* cv = npj_obj_get(icon_src, ck);
            if (cv && cv->type == NpJsonValue::J_STR && npj_color_valid(cv->str)) {
                NpJsonValue val;
                val.type = NpJsonValue::J_STR;
                val.str = npj_trim(cv->str);
                npj_obj_set(icon.obj["default"], ck, std::move(val));
            }
        }
        const char* modes[] = {"default", "light", "dark"};
        for (const char* m : modes) {
            const NpJsonValue* sub = npj_obj_get(icon_src, m);
            if (!sub || sub->type != NpJsonValue::J_OBJ) continue;
            for (const char* ck : color_keys) {
                const NpJsonValue* cv = npj_obj_get(sub, ck);
                if (cv && cv->type == NpJsonValue::J_STR && npj_color_valid(cv->str)) {
                    NpJsonValue val;
                    val.type = NpJsonValue::J_STR;
                    val.str = npj_trim(cv->str);
                    npj_obj_set(icon.obj[m], ck, std::move(val));
                }
            }
        }
    }
    theme->obj["icon"] = std::move(icon);
    return theme;
}

EXPORT void* np_theme_parse(void* data_doc, const char* base_dir, void* allowed_doc) {
    if (!data_doc || !allowed_doc) return nullptr;
    NpJsonValue* allowed_arr = (NpJsonValue*)allowed_doc;
    if (allowed_arr->type != NpJsonValue::J_ARR) return nullptr;
    std::unordered_set<std::string> allowed;
    for (const auto& it : allowed_arr->arr) {
        if (it.type == NpJsonValue::J_STR) allowed.insert(it.str);
    }
    return npj_theme_parse_obj(*(NpJsonValue*)data_doc, base_dir ? std::string(base_dir) : std::string(), allowed);
}

EXPORT void* np_theme_load_file(const char* path, void* allowed_doc) {
    if (!path || !allowed_doc) return nullptr;
    std::string data;
    if (!npj_read_file_bytes(path, data)) return nullptr;
    NpJsonValue root;
    if (!npj_parse_doc(data, root) || root.type != NpJsonValue::J_OBJ) return nullptr;
    NpJsonValue* allowed_arr = (NpJsonValue*)allowed_doc;
    if (allowed_arr->type != NpJsonValue::J_ARR) return nullptr;
    std::unordered_set<std::string> allowed;
    for (const auto& it : allowed_arr->arr) {
        if (it.type == NpJsonValue::J_STR) allowed.insert(it.str);
    }
    std::string base_dir;
    try {
        fs::path p = fs::u8path(path);
        if (p.is_relative()) p = fs::absolute(p);
        base_dir = p.parent_path().u8string();
    } catch (...) {}
    return npj_theme_parse_obj(root, base_dir, allowed);
}

static bool npj_theme_has_content(const NpJsonValue* theme) {
    if (!theme || theme->type != NpJsonValue::J_OBJ) return false;
    const NpJsonValue* light = npj_obj_get(theme, "light");
    const NpJsonValue* dark = npj_obj_get(theme, "dark");
    if ((light && light->type == NpJsonValue::J_OBJ && !light->keys.empty()) ||
        (dark && dark->type == NpJsonValue::J_OBJ && !dark->keys.empty())) return true;
    const NpJsonValue* icon = npj_obj_get(theme, "icon");
    if (!icon || icon->type != NpJsonValue::J_OBJ) return false;
    const NpJsonValue* file = npj_obj_get(icon, "file");
    if (file && file->type == NpJsonValue::J_STR && !file->str.empty()) return true;
    const char* subs[] = {"default", "light", "dark"};
    for (const char* s : subs) {
        const NpJsonValue* sub = npj_obj_get(icon, s);
        if (sub && sub->type == NpJsonValue::J_OBJ && !sub->keys.empty()) return true;
    }
    return false;
}

EXPORT int np_theme_save_file(const char* path, void* theme_doc) {
    if (!path || !theme_doc) return 0;
    NpJsonValue* theme = (NpJsonValue*)theme_doc;
    if (theme->type != NpJsonValue::J_OBJ) return 0;
    NpJsonValue payload;
    payload.type = NpJsonValue::J_OBJ;
    const NpJsonValue* vname = npj_obj_get(theme, "name");
    const NpJsonValue* vmode = npj_obj_get(theme, "mode");
    const NpJsonValue* vlight = npj_obj_get(theme, "light");
    const NpJsonValue* vdark = npj_obj_get(theme, "dark");
    const NpJsonValue* vicon = npj_obj_get(theme, "icon");
    NpJsonValue name_v;
    name_v.type = NpJsonValue::J_STR;
    name_v.str = vname ? npj_to_str(vname) : "Imported Theme";
    npj_obj_set(payload, "name", std::move(name_v));
    NpJsonValue base_v;
    base_v.type = NpJsonValue::J_STR;
    base_v.str = vmode ? npj_to_str(vmode) : "both";
    npj_obj_set(payload, "base", std::move(base_v));
    NpJsonValue light_v;
    light_v.type = NpJsonValue::J_OBJ;
    if (vlight && vlight->type == NpJsonValue::J_OBJ) {
        for (const auto& k : vlight->keys) {
            auto it = vlight->obj.find(k);
            if (it != vlight->obj.end()) npj_obj_set(light_v, k, it->second);
        }
    }
    npj_obj_set(payload, "light", std::move(light_v));
    NpJsonValue dark_v;
    dark_v.type = NpJsonValue::J_OBJ;
    if (vdark && vdark->type == NpJsonValue::J_OBJ) {
        for (const auto& k : vdark->keys) {
            auto it = vdark->obj.find(k);
            if (it != vdark->obj.end()) npj_obj_set(dark_v, k, it->second);
        }
    }
    npj_obj_set(payload, "dark", std::move(dark_v));
    NpJsonValue icon_v;
    icon_v.type = NpJsonValue::J_OBJ;
    icon_v.keys = {"file", "default", "light", "dark"};
    icon_v.obj["file"] = NpJsonValue();
    icon_v.obj["file"].type = NpJsonValue::J_NULL;
    const NpJsonValue* ifile = npj_obj_get(vicon, "file");
    if (ifile && ifile->type == NpJsonValue::J_STR) {
        icon_v.obj["file"].type = NpJsonValue::J_STR;
        icon_v.obj["file"].str = ifile->str;
    }
    const char* icon_subs[] = {"default", "light", "dark"};
    for (const char* sub : icon_subs) {
        NpJsonValue obj_v;
        obj_v.type = NpJsonValue::J_OBJ;
        const NpJsonValue* src = npj_obj_get(vicon, sub);
        if (src && src->type == NpJsonValue::J_OBJ) {
            for (const auto& k : src->keys) {
                auto it = src->obj.find(k);
                if (it != src->obj.end()) npj_obj_set(obj_v, k, it->second);
            }
        }
        icon_v.obj[sub] = std::move(obj_v);
    }
    npj_obj_set(payload, "icon", std::move(icon_v));
    std::string text = npj_dump(payload, 2);
    return npj_write_atomic_bytes(path, text) ? 1 : 0;
}

EXPORT void* np_theme_list_dir(const char* dir, void* allowed_doc) {
    if (!dir || !allowed_doc) return nullptr;
    NpJsonValue* allowed_arr = (NpJsonValue*)allowed_doc;
    if (allowed_arr->type != NpJsonValue::J_ARR) return nullptr;
    std::unordered_set<std::string> allowed;
    for (const auto& it : allowed_arr->arr) {
        if (it.type == NpJsonValue::J_STR) allowed.insert(it.str);
    }
    NpJsonValue* out = npj_new(NpJsonValue::J_ARR);
    try {
        fs::path base = fs::u8path(dir);
        std::error_code ec;
        if (!fs::is_directory(base, ec)) return out;
        std::vector<std::string> names;
        for (auto& de : fs::directory_iterator(base, ec)) {
            if (ec) break;
            if (!de.is_regular_file()) continue;
            std::string fn = de.path().filename().u8string();
            std::string low = npj_ascii_lower(fn);
            if (low.size() < 5 || low.substr(low.size() - 5) != ".json") continue;
            names.push_back(fn);
        }
        std::stable_sort(names.begin(), names.end(), [](const std::string& a, const std::string& b) {
            return npj_ascii_lower(a) < npj_ascii_lower(b);
        });
        for (const auto& fname : names) {
            fs::path fp = base / fs::u8path(fname);
            std::string data;
            if (!npj_read_file_bytes(fp.u8string(), data)) continue;
            NpJsonValue root;
            if (!npj_parse_doc(data, root) || root.type != NpJsonValue::J_OBJ) continue;
            fs::path abs = fp;
            if (abs.is_relative()) abs = fs::absolute(abs);
            NpJsonValue* theme = npj_theme_parse_obj(root, abs.parent_path().u8string(), allowed);
            if (!theme) continue;
            if (!npj_theme_has_content(theme)) { delete theme; continue; }
            NpJsonValue entry;
            entry.type = NpJsonValue::J_OBJ;
            NpJsonValue fv; fv.type = NpJsonValue::J_STR; fv.str = fname;
            npj_obj_set(entry, "file", std::move(fv));
            NpJsonValue pv; pv.type = NpJsonValue::J_STR; pv.str = fp.u8string();
            npj_obj_set(entry, "path", std::move(pv));
            const NpJsonValue* tn = npj_obj_get(theme, "name");
            std::string tname = tn ? npj_to_str(tn) : "";
            if (tname.empty()) {
                size_t dot = fname.rfind('.');
                tname = dot == std::string::npos ? fname : fname.substr(0, dot);
            }
            NpJsonValue nv; nv.type = NpJsonValue::J_STR; nv.str = tname;
            npj_obj_set(entry, "name", std::move(nv));
            const NpJsonValue* tm = npj_obj_get(theme, "mode");
            NpJsonValue mv; mv.type = NpJsonValue::J_STR; mv.str = tm ? npj_to_str(tm) : "both";
            npj_obj_set(entry, "mode", std::move(mv));
            npj_obj_set_ptr(entry, "theme", theme);
            delete theme;
            NpJsonValue* ep = npj_clone(entry);
            out->arr.push_back(std::move(*ep));
            delete ep;
        }
    } catch (...) {}
    return out;
}

static const char* NPJ_UDL_RESERVED[] = {
    "text","cpp","c","python","java","javascript","typescript",
    "go","rust","csharp","php","ruby","kotlin","swift",
    "html","xml","css","scss","json","yaml","toml","ini",
    "markdown","sql","bash","powershell","batch",
    "docker","make","cmake","diff","lua","perl","r",
    "verilog","systemverilog","vhdl","terraform","hcl",
    "auto","auto (by file extension)","text_only","text only",
    "c++","java/c#/kotlin/scala/groovy","javascript/typescript","html/xml",
    "batch/powershell","ini/config","verilog/systemverilog",
    "terraform/hcl","dockerfile","makefile"
};

EXPORT int np_udl_name_reserved(const char* name) {
    if (!name) return 1;
    std::string low = npj_ascii_lower(npj_trim(std::string(name)));
    for (const char* r : NPJ_UDL_RESERVED) {
        if (low == r) return 1;
    }
    return 0;
}

static bool npj_udl_as_bool(const NpJsonValue* v, bool defval) {
    if (!v) return defval;
    if (v->type == NpJsonValue::J_BOOL) return v->b;
    if (v->type == NpJsonValue::J_NUM) return v->is_int ? v->i64 != 0 : v->num != 0.0;
    if (v->type == NpJsonValue::J_STR) {
        std::string s = npj_ascii_lower(npj_trim(v->str));
        if (s == "true" || s == "1" || s == "yes" || s == "on") return true;
        if (s.empty() || s == "false" || s == "0" || s == "no" || s == "off") return false;
    }
    return defval;
}

static std::vector<std::string> npj_udl_tokens(const NpJsonValue* v, bool split_commas) {
    std::vector<std::string> raw_items;
    if (!v) return {};
    if (v->type == NpJsonValue::J_STR) raw_items.push_back(v->str);
    else if (v->type == NpJsonValue::J_ARR) {
        for (const auto& it : v->arr) if (it.type == NpJsonValue::J_STR) raw_items.push_back(it.str);
    }
    std::vector<std::string> out;
    for (const auto& item : raw_items) {
        std::string cur;
        for (size_t i = 0; i <= item.size(); i++) {
            char c = i < item.size() ? item[i] : ' ';
            unsigned char uc = (unsigned char)c;
            bool sep = uc <= ' ' || (split_commas && c == ',');
            if (sep) {
                std::string t = npj_trim(cur);
                if (!t.empty()) out.push_back(t);
                cur.clear();
            } else cur.push_back(c);
        }
    }
    return out;
}

static std::vector<std::string> npj_dedupe(const std::vector<std::string>& items) {
    std::vector<std::string> out;
    std::unordered_set<std::string> seen;
    for (const auto& s : items) {
        if (s.empty() || !seen.insert(s).second) continue;
        out.push_back(s);
    }
    return out;
}

static NpJsonValue npj_str_array(const std::vector<std::string>& items) {
    NpJsonValue arr;
    arr.type = NpJsonValue::J_ARR;
    for (const auto& s : items) {
        NpJsonValue v;
        v.type = NpJsonValue::J_STR;
        v.str = s;
        arr.arr.push_back(std::move(v));
    }
    return arr;
}

static NpJsonValue* npj_udl_normalize_obj(const NpJsonValue* raw) {
    if (!raw || raw->type != NpJsonValue::J_OBJ) return nullptr;
    const NpJsonValue* vname = npj_obj_get(raw, "name");
    std::string name = (vname && npj_truthy(vname)) ? npj_trim(npj_to_str(vname)) : "";
    if (name.empty()) return nullptr;
    if (np_udl_name_reserved(name.c_str())) return nullptr;
    std::vector<std::string> exts;
    const NpJsonValue* vext = npj_obj_get(raw, "extensions");
    for (std::string tok : npj_udl_tokens(vext, true)) {
        std::string e = npj_ascii_lower(tok);
        if (e.rfind("*.", 0) == 0) e = e.substr(2);
        else if (!e.empty() && e[0] == '.') e = e.substr(1);
        if (!e.empty() && e != "*" && e != ".") exts.push_back(e);
    }
    exts = npj_dedupe(exts);
    std::vector<std::string> lcs = npj_dedupe(npj_udl_tokens(npj_obj_get(raw, "line_comments"), false));
    const NpJsonValue* vbs = npj_obj_get(raw, "block_comment_start");
    const NpJsonValue* vbe = npj_obj_get(raw, "block_comment_end");
    std::string bstart = (vbs && npj_truthy(vbs)) ? npj_trim(npj_to_str(vbs)) : "";
    std::string bend = (vbe && npj_truthy(vbe)) ? npj_trim(npj_to_str(vbe)) : "";
    if (bstart.empty() || bend.empty()) { bstart.clear(); bend.clear(); }
    std::vector<std::string> delims = npj_dedupe(npj_udl_tokens(npj_obj_get(raw, "string_delimiters"), false));
    std::string esc = "\\";
    const NpJsonValue* vesc = npj_obj_get(raw, "escape_char");
    if (vesc) esc = (vesc->type == NpJsonValue::J_NULL) ? "" : npj_trim(npj_to_str(vesc));
    std::string esc_low = npj_ascii_lower(esc);
    if (esc_low.empty() || esc_low == "none" || esc_low == "off") esc.clear();
    if (esc.size() > 4) {
        size_t n = 0, count = 0;
        while (n < esc.size() && count < 4) {
            unsigned char c = (unsigned char)esc[n];
            size_t l = 1;
            if ((c & 0xE0) == 0xC0) l = 2;
            else if ((c & 0xF0) == 0xE0) l = 3;
            else if ((c & 0xF8) == 0xF0) l = 4;
            if (n + l > esc.size()) l = 1;
            n += l;
            count++;
        }
        esc = esc.substr(0, n);
    }
    auto words = [&](const char* key) -> std::vector<std::string> {
        return npj_dedupe(npj_udl_tokens(npj_obj_get(raw, key), true));
    };
    NpJsonValue* out = npj_new(NpJsonValue::J_OBJ);
    out->keys = {
        "name","extensions","case_sensitive","keywords","types","builtins",
        "line_comments","block_comment_start","block_comment_end",
        "string_delimiters","escape_char","numbers","multiline_strings","fold_brackets"
    };
    NpJsonValue nv; nv.type = NpJsonValue::J_STR; nv.str = name;
    out->obj["name"] = std::move(nv);
    out->obj["extensions"] = npj_str_array(exts);
    out->obj["case_sensitive"] = NpJsonValue();
    out->obj["case_sensitive"].type = NpJsonValue::J_BOOL;
    out->obj["case_sensitive"].b = npj_udl_as_bool(npj_obj_get(raw, "case_sensitive"), false);
    out->obj["keywords"] = npj_str_array(words("keywords"));
    out->obj["types"] = npj_str_array(words("types"));
    out->obj["builtins"] = npj_str_array(words("builtins"));
    out->obj["line_comments"] = npj_str_array(lcs);
    NpJsonValue bs; bs.type = NpJsonValue::J_STR; bs.str = bstart;
    out->obj["block_comment_start"] = std::move(bs);
    NpJsonValue be; be.type = NpJsonValue::J_STR; be.str = bend;
    out->obj["block_comment_end"] = std::move(be);
    out->obj["string_delimiters"] = npj_str_array(delims);
    NpJsonValue ev; ev.type = NpJsonValue::J_STR; ev.str = esc;
    out->obj["escape_char"] = std::move(ev);
    const NpJsonValue* vnum = npj_obj_get(raw, "numbers");
    const NpJsonValue* vmulti = npj_obj_get(raw, "multiline_strings");
    const NpJsonValue* vfold = npj_obj_get(raw, "fold_brackets");
    out->obj["numbers"] = NpJsonValue();
    out->obj["numbers"].type = NpJsonValue::J_BOOL;
    out->obj["numbers"].b = npj_udl_as_bool(vnum, true);
    out->obj["multiline_strings"] = NpJsonValue();
    out->obj["multiline_strings"].type = NpJsonValue::J_BOOL;
    out->obj["multiline_strings"].b = npj_udl_as_bool(vmulti, false);
    out->obj["fold_brackets"] = NpJsonValue();
    out->obj["fold_brackets"].type = NpJsonValue::J_BOOL;
    out->obj["fold_brackets"].b = npj_udl_as_bool(vfold, true);
    return out;
}

EXPORT void* np_udl_normalize(void* raw_doc) {
    if (!raw_doc) return nullptr;
    return npj_udl_normalize_obj((NpJsonValue*)raw_doc);
}

EXPORT void* np_udl_parse_file(const char* path) {
    NpJsonValue* res = npj_new(NpJsonValue::J_OBJ);
    auto make_err = [&](const std::string& msg) -> NpJsonValue* {
        NpJsonValue okv; okv.type = NpJsonValue::J_BOOL; okv.b = false;
        npj_obj_set(*res, "ok", std::move(okv));
        NpJsonValue ev; ev.type = NpJsonValue::J_STR; ev.str = msg;
        npj_obj_set(*res, "error", std::move(ev));
        return res;
    };
    std::string data;
    if (!path || !npj_read_file_bytes(path, data)) return make_err("Invalid UDL file: unable to read file");
    NpJsonValue root;
    if (!npj_parse_doc(data, root)) return make_err("Invalid UDL file: invalid JSON");
    const NpJsonValue* raw_list = nullptr;
    if (root.type == NpJsonValue::J_OBJ) {
        const NpJsonValue* langs = npj_obj_get(&root, "languages");
        if (langs && langs->type == NpJsonValue::J_ARR) raw_list = langs;
        else raw_list = &root;
    } else if (root.type == NpJsonValue::J_ARR) {
        raw_list = &root;
    } else {
        return make_err("Invalid UDL file: expected a JSON object or list.");
    }
    if (!raw_list || raw_list->arr.empty()) return make_err("No language definitions found in file.");
    NpJsonValue defs;
    defs.type = NpJsonValue::J_ARR;
    int skipped = 0;
    for (const auto& raw : raw_list->arr) {
        NpJsonValue* norm = npj_udl_normalize_obj(&raw);
        if (!norm) { skipped++; continue; }
        defs.arr.push_back(std::move(*norm));
        delete norm;
    }
    if (defs.arr.empty()) return make_err("No valid language definitions found in file.");
    NpJsonValue okv; okv.type = NpJsonValue::J_BOOL; okv.b = true;
    npj_obj_set(*res, "ok", std::move(okv));
    npj_obj_set(*res, "defs", std::move(defs));
    NpJsonValue sk; sk.type = NpJsonValue::J_NUM; sk.is_int = true; sk.i64 = skipped; sk.num = skipped;
    npj_obj_set(*res, "skipped", std::move(sk));
    return res;
}

EXPORT void* np_udl_merge(void* existing_doc, void* incoming_doc) {
    NpJsonValue* out_arr = npj_new(NpJsonValue::J_ARR);
    std::unordered_map<std::string, size_t> index;
    auto add_list = [&](const NpJsonValue* list, int* added, int* replaced) {
        if (!list || list->type != NpJsonValue::J_ARR) return;
        for (const auto& item : list->arr) {
            NpJsonValue* norm = npj_udl_normalize_obj(&item);
            if (!norm) continue;
            const NpJsonValue* nv = npj_obj_get(norm, "name");
            std::string key = npj_ascii_lower(nv ? nv->str : "");
            auto it = index.find(key);
            if (it != index.end()) {
                out_arr->arr[it->second] = std::move(*norm);
                if (replaced) (*replaced)++;
            } else {
                index[key] = out_arr->arr.size();
                out_arr->arr.push_back(std::move(*norm));
                if (added) (*added)++;
            }
            delete norm;
        }
    };
    add_list(existing_doc ? (NpJsonValue*)existing_doc : nullptr, nullptr, nullptr);
    int added = 0, replaced = 0;
    add_list(incoming_doc ? (NpJsonValue*)incoming_doc : nullptr, &added, &replaced);
    NpJsonValue* res = npj_new(NpJsonValue::J_OBJ);
    npj_obj_set(*res, "languages", std::move(*out_arr));
    delete out_arr;
    NpJsonValue av; av.type = NpJsonValue::J_NUM; av.is_int = true; av.i64 = added; av.num = added;
    npj_obj_set(*res, "added", std::move(av));
    NpJsonValue rv; rv.type = NpJsonValue::J_NUM; rv.is_int = true; rv.i64 = replaced; rv.num = replaced;
    npj_obj_set(*res, "replaced", std::move(rv));
    return res;
}

struct NpXmlNode {
    std::string tag;
    std::vector<std::pair<std::string, std::string>> attrs;
    std::string text;
    std::vector<NpXmlNode*> children;
};

static const std::string* npj_xml_attr(const NpXmlNode* node, const std::string& name) {
    if (!node) return nullptr;
    for (const auto& kv : node->attrs) {
        if (kv.first == name) return &kv.second;
    }
    return nullptr;
}

static std::string npj_cp_utf8(uint32_t cp) {
    std::string out;
    if (cp < 0x80) out.push_back((char)cp);
    else if (cp < 0x800) {
        out.push_back((char)(0xC0 | (cp >> 6)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    } else if (cp < 0x10000) {
        out.push_back((char)(0xE0 | (cp >> 12)));
        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    } else {
        out.push_back((char)(0xF0 | (cp >> 18)));
        out.push_back((char)(0x80 | ((cp >> 12) & 0x3F)));
        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    }
    return out;
}

static std::string npj_xml_decode(const std::string& s) {
    std::string out;
    size_t i = 0;
    while (i < s.size()) {
        if (s[i] == '&') {
            size_t semi = s.find(';', i + 1);
            if (semi != std::string::npos && semi - i <= 12) {
                std::string ent = s.substr(i + 1, semi - i - 1);
                if (ent == "amp") { out.push_back('&'); i = semi + 1; continue; }
                if (ent == "lt") { out.push_back('<'); i = semi + 1; continue; }
                if (ent == "gt") { out.push_back('>'); i = semi + 1; continue; }
                if (ent == "quot") { out.push_back('"'); i = semi + 1; continue; }
                if (ent == "apos") { out.push_back('\''); i = semi + 1; continue; }
                if (!ent.empty() && ent[0] == '#') {
                    uint32_t cp = 0;
                    bool ok = false;
                    try {
                        if (ent.size() > 2 && (ent[1] == 'x' || ent[1] == 'X')) {
                            size_t pos = 0;
                            cp = (uint32_t)std::stoul(ent.substr(2), &pos, 16);
                            ok = pos == ent.size() - 2;
                        } else if (ent.size() > 1) {
                            size_t pos = 0;
                            cp = (uint32_t)std::stoul(ent.substr(1), &pos, 10);
                            ok = pos == ent.size() - 1;
                        }
                    } catch (...) { ok = false; }
                    if (ok && cp > 0 && cp <= 0x10FFFF) {
                        out += npj_cp_utf8(cp);
                        i = semi + 1;
                        continue;
                    }
                }
            }
        }
        out.push_back(s[i++]);
    }
    return out;
}

static bool npj_xml_parse(const std::string& src, std::vector<std::unique_ptr<NpXmlNode>>& arena, NpXmlNode*& root) {
    size_t i = 0;
    if (src.size() >= 3 && (unsigned char)src[0] == 0xEF &&
        (unsigned char)src[1] == 0xBB && (unsigned char)src[2] == 0xBF) i = 3;
    arena.push_back(std::make_unique<NpXmlNode>());
    root = arena.back().get();
    std::vector<NpXmlNode*> stack;
    stack.push_back(root);
    auto push_child = [&](const std::string& tag) -> NpXmlNode* {
        auto node = std::make_unique<NpXmlNode>();
        node->tag = tag;
        NpXmlNode* ptr = node.get();
        arena.push_back(std::move(node));
        stack.back()->children.push_back(ptr);
        return ptr;
    };
    while (i < src.size()) {
        if (src[i] != '<') {
            size_t next = src.find('<', i);
            if (next == std::string::npos) next = src.size();
            std::string text = npj_xml_decode(src.substr(i, next - i));
            if (stack.size() > 1) stack.back()->text += text;
            i = next;
            continue;
        }
        if (src.compare(i, 4, "<!--") == 0) {
            size_t e = src.find("-->", i + 4);
            if (e == std::string::npos) return false;
            i = e + 3;
            continue;
        }
        if (src.compare(i, 9, "<![CDATA[") == 0) {
            size_t e = src.find("]]>", i + 9);
            if (e == std::string::npos) return false;
            if (stack.size() > 1) stack.back()->text += src.substr(i + 9, e - i - 9);
            i = e + 3;
            continue;
        }
        if (src.compare(i, 2, "<?") == 0) {
            size_t e = src.find("?>", i + 2);
            if (e == std::string::npos) return false;
            i = e + 2;
            continue;
        }
        if (src.compare(i, 2, "<!") == 0) {
            size_t e = src.find('>', i + 2);
            if (e == std::string::npos) return false;
            i = e + 1;
            continue;
        }
        if (src.compare(i, 2, "</") == 0) {
            i += 2;
            size_t start = i;
            while (i < src.size() && !std::isspace((unsigned char)src[i]) && src[i] != '>') i++;
            std::string tag = src.substr(start, i - start);
            size_t e = src.find('>', i);
            if (e == std::string::npos) return false;
            if (stack.size() <= 1 || stack.back()->tag != tag) return false;
            stack.pop_back();
            i = e + 1;
            continue;
        }
        i++;
        size_t start = i;
        while (i < src.size() && !std::isspace((unsigned char)src[i]) && src[i] != '>' && src[i] != '/') i++;
        std::string tag = src.substr(start, i - start);
        if (tag.empty()) return false;
        NpXmlNode* node = push_child(tag);
        bool self_close = false;
        while (i < src.size()) {
            while (i < src.size() && std::isspace((unsigned char)src[i])) i++;
            if (i >= src.size()) return false;
            if (src[i] == '>') { i++; break; }
            if (src[i] == '/' && i + 1 < src.size() && src[i + 1] == '>') { self_close = true; i += 2; break; }
            size_t an = i;
            while (i < src.size() && !std::isspace((unsigned char)src[i]) && src[i] != '=' && src[i] != '>' && src[i] != '/') i++;
            std::string aname = src.substr(an, i - an);
            if (aname.empty()) return false;
            while (i < src.size() && std::isspace((unsigned char)src[i])) i++;
            std::string aval;
            if (i < src.size() && src[i] == '=') {
                i++;
                while (i < src.size() && std::isspace((unsigned char)src[i])) i++;
                if (i >= src.size()) return false;
                if (src[i] == '"' || src[i] == '\'') {
                    char q = src[i++];
                    size_t vs = i;
                    while (i < src.size() && src[i] != q) i++;
                    if (i >= src.size()) return false;
                    aval = npj_xml_decode(src.substr(vs, i - vs));
                    i++;
                } else {
                    size_t vs = i;
                    while (i < src.size() && !std::isspace((unsigned char)src[i]) && src[i] != '>') i++;
                    aval = npj_xml_decode(src.substr(vs, i - vs));
                }
            }
            node->attrs.push_back({aname, aval});
        }
        if (!self_close) stack.push_back(node);
    }
    if (stack.size() != 1) return false;
    return !root->children.empty();
}

static void npj_collect_auto(const NpXmlNode* node, std::vector<const NpXmlNode*>& out) {
    if (!node) return;
    if (node->tag == "AutoComplete") out.push_back(node);
    for (const auto* ch : node->children) npj_collect_auto(ch, out);
}

static std::vector<const NpXmlNode*> npj_direct_children(const NpXmlNode* node, const char* tag) {
    std::vector<const NpXmlNode*> out;
    if (!node) return out;
    for (const auto* ch : node->children) {
        if (ch->tag == tag) out.push_back(ch);
    }
    return out;
}

static std::string npj_api_leaf(const std::string& raw) {
    std::string text = npj_trim(raw);
    const char* seps[] = {"->", "::", "."};
    for (const char* sep : seps) {
        std::string s(sep);
        size_t pos = text.rfind(s);
        if (pos != std::string::npos) text = text.substr(pos + s.size());
    }
    return npj_trim(text);
}

static bool npj_is_variadic_param(const std::string& raw) {
    std::string p = npj_trim(raw);
    if (p.empty()) return false;
    if (p.find("...") != std::string::npos) return true;
    size_t stars = 0;
    while (stars < p.size() && p[stars] == '*') stars++;
    if (stars < 1 || stars > 2) return false;
    if (stars >= p.size()) return false;
    unsigned char c = (unsigned char)p[stars];
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_';
}

static std::string npj_join_params(const std::vector<std::string>& params) {
    std::string out;
    for (size_t i = 0; i < params.size(); i++) {
        if (i) out += ", ";
        out += params[i];
    }
    return out;
}

static NpJsonValue* npj_autocomplete_entry(const NpXmlNode* node) {
    const std::string* lang_attr = npj_xml_attr(node, "language");
    std::string language = lang_attr ? npj_trim(*lang_attr) : "";
    if (language.empty()) return nullptr;
    const std::string* ign = npj_xml_attr(node, "ignoreCase");
    std::string ignore_raw = ign ? npj_ascii_lower(npj_trim(*ign)) : "yes";
    bool ignore_case = !(ignore_raw == "no" || ignore_raw == "false" || ignore_raw == "0");
    NpJsonValue* entry = npj_new(NpJsonValue::J_OBJ);
    NpJsonValue lang_v; lang_v.type = NpJsonValue::J_STR; lang_v.str = language;
    npj_obj_set(*entry, "language", std::move(lang_v));
    NpJsonValue ign_v; ign_v.type = NpJsonValue::J_BOOL; ign_v.b = ignore_case;
    npj_obj_set(*entry, "ignore_case", std::move(ign_v));
    NpJsonValue symbols;
    symbols.type = NpJsonValue::J_OBJ;
    for (const NpXmlNode* kw : npj_direct_children(node, "KeyWord")) {
        const std::string* name_attr = npj_xml_attr(kw, "name");
        std::string name = name_attr ? npj_trim(*name_attr) : "";
        if (name.empty()) continue;
        const std::string* func_attr = npj_xml_attr(kw, "func");
        std::string func_raw = func_attr ? npj_ascii_lower(npj_trim(*func_attr)) : "no";
        bool func = (func_raw == "yes" || func_raw == "true" || func_raw == "1");
        NpJsonValue overloads;
        overloads.type = NpJsonValue::J_ARR;
        NpJsonValue signatures;
        signatures.type = NpJsonValue::J_ARR;
        for (const NpXmlNode* ov : npj_direct_children(kw, "Overload")) {
            NpJsonValue params_v;
            params_v.type = NpJsonValue::J_ARR;
            std::vector<std::string> params;
            for (const NpXmlNode* param : npj_direct_children(ov, "Param")) {
                const std::string* pn = npj_xml_attr(param, "name");
                std::string pname = pn ? *pn : npj_trim(param->text);
                pname = npj_trim(pname);
                if (!pname.empty()) {
                    params.push_back(pname);
                    NpJsonValue pv; pv.type = NpJsonValue::J_STR; pv.str = pname;
                    params_v.arr.push_back(std::move(pv));
                }
            }
            const std::string* rv_attr = npj_xml_attr(ov, "retVal");
            const std::string* dv_attr = npj_xml_attr(ov, "descr");
            std::string ret = rv_attr ? npj_trim(*rv_attr) : "";
            std::string descr = dv_attr ? npj_trim(*dv_attr) : "";
            int min_params = 0, max_params = 0;
            bool variadic = false;
            for (const auto& p : params) {
                if (npj_is_variadic_param(p)) { variadic = true; continue; }
                max_params++;
                if (p.find('=') == std::string::npos) min_params++;
            }
            if (variadic) max_params = 999;
            NpJsonValue ov_obj;
            ov_obj.type = NpJsonValue::J_OBJ;
            NpJsonValue ret_v; ret_v.type = NpJsonValue::J_STR; ret_v.str = ret;
            npj_obj_set(ov_obj, "ret", std::move(ret_v));
            NpJsonValue d_v; d_v.type = NpJsonValue::J_STR; d_v.str = descr;
            npj_obj_set(ov_obj, "descr", std::move(d_v));
            NpJsonValue params_copy = params_v;
            npj_obj_set(ov_obj, "params", std::move(params_copy));
            NpJsonValue* ovp = npj_clone(ov_obj);
            overloads.arr.push_back(std::move(*ovp));
            delete ovp;
            NpJsonValue sig_obj;
            sig_obj.type = NpJsonValue::J_OBJ;
            std::string sig_text = (ret.empty() ? std::string() : ret + " ") + name + "(" + npj_join_params(params) + ")";
            NpJsonValue st; st.type = NpJsonValue::J_STR; st.str = sig_text;
            npj_obj_set(sig_obj, "text", std::move(st));
            NpJsonValue sd; sd.type = NpJsonValue::J_STR; sd.str = descr;
            npj_obj_set(sig_obj, "descr", std::move(sd));
            npj_obj_set(sig_obj, "params", std::move(params_v));
            NpJsonValue minv; minv.type = NpJsonValue::J_NUM; minv.is_int = true; minv.i64 = min_params; minv.num = min_params;
            npj_obj_set(sig_obj, "min_params", std::move(minv));
            NpJsonValue maxv; maxv.type = NpJsonValue::J_NUM; maxv.is_int = true; maxv.i64 = max_params; maxv.num = max_params;
            npj_obj_set(sig_obj, "max_params", std::move(maxv));
            signatures.arr.push_back(std::move(sig_obj));
        }
        if (func) {
            if (overloads.arr.empty()) {
                NpJsonValue ov_obj;
                ov_obj.type = NpJsonValue::J_OBJ;
                NpJsonValue rv; rv.type = NpJsonValue::J_STR; rv.str = "";
                npj_obj_set(ov_obj, "ret", std::move(rv));
                npj_obj_set(ov_obj, "descr", std::move(rv));
                NpJsonValue pv; pv.type = NpJsonValue::J_ARR;
                npj_obj_set(ov_obj, "params", std::move(pv));
                overloads.arr.push_back(std::move(ov_obj));
                NpJsonValue sig_obj;
                sig_obj.type = NpJsonValue::J_OBJ;
                NpJsonValue st; st.type = NpJsonValue::J_STR; st.str = name + "(...)";
                npj_obj_set(sig_obj, "text", std::move(st));
                NpJsonValue sd; sd.type = NpJsonValue::J_STR; sd.str = "";
                npj_obj_set(sig_obj, "descr", std::move(sd));
                NpJsonValue pv2; pv2.type = NpJsonValue::J_ARR;
                npj_obj_set(sig_obj, "params", std::move(pv2));
                NpJsonValue minv; minv.type = NpJsonValue::J_NUM; minv.is_int = true; minv.i64 = 0; minv.num = 0;
                npj_obj_set(sig_obj, "min_params", std::move(minv));
                NpJsonValue maxv; maxv.type = NpJsonValue::J_NUM; maxv.is_int = true; maxv.i64 = 999; maxv.num = 999;
                npj_obj_set(sig_obj, "max_params", std::move(maxv));
                signatures.arr.push_back(std::move(sig_obj));
            }
        } else {
            overloads.arr.clear();
            signatures.arr.clear();
        }
        auto prev_it = symbols.obj.find(name);
        if (prev_it != symbols.obj.end()) {
            NpJsonValue* prev = &prev_it->second;
            const NpJsonValue* prev_ovs = npj_obj_get(prev, "overloads");
            if (prev_ovs && prev_ovs->type == NpJsonValue::J_ARR && !prev_ovs->arr.empty()) {
                NpJsonValue* povs = &prev->obj["overloads"];
                NpJsonValue* psigs = &prev->obj["signatures"];
                for (const auto& item : overloads.arr) {
                    NpJsonValue* c = npj_clone(item);
                    povs->arr.push_back(std::move(*c));
                    delete c;
                }
                for (const auto& item : signatures.arr) {
                    NpJsonValue* c = npj_clone(item);
                    psigs->arr.push_back(std::move(*c));
                    delete c;
                }
                const NpJsonValue* pfunc = npj_obj_get(prev, "func");
                bool pf = pfunc && pfunc->type == NpJsonValue::J_BOOL && pfunc->b;
                prev->obj["func"].type = NpJsonValue::J_BOOL;
                prev->obj["func"].b = pf || func;
                continue;
            }
        }
        NpJsonValue sym;
        sym.type = NpJsonValue::J_OBJ;
        NpJsonValue nm; nm.type = NpJsonValue::J_STR; nm.str = name;
        npj_obj_set(sym, "name", std::move(nm));
        NpJsonValue lf; lf.type = NpJsonValue::J_STR; lf.str = npj_api_leaf(name);
        npj_obj_set(sym, "leaf", std::move(lf));
        NpJsonValue fv; fv.type = NpJsonValue::J_BOOL; fv.b = func;
        npj_obj_set(sym, "func", std::move(fv));
        npj_obj_set(sym, "overloads", std::move(overloads));
        npj_obj_set(sym, "signatures", std::move(signatures));
        npj_obj_set(symbols, name, std::move(sym));
    }
    npj_obj_set(*entry, "symbols", std::move(symbols));
    return entry;
}

static NpJsonValue* npj_parse_autocomplete_file(const std::string& path, bool& ok) {
    ok = false;
    std::string data;
    if (!npj_read_file_bytes(path, data)) return nullptr;
    std::vector<std::unique_ptr<NpXmlNode>> arena;
    NpXmlNode* root = nullptr;
    if (!npj_xml_parse(data, arena, root)) return nullptr;
    std::vector<const NpXmlNode*> nodes;
    if (!root->children.empty() && root->children[0]->tag == "AutoComplete") {
        nodes.push_back(root->children[0]);
    } else {
        for (const auto* ch : root->children) npj_collect_auto(ch, nodes);
    }
    NpJsonValue* out = npj_new(NpJsonValue::J_ARR);
    for (const auto* node : nodes) {
        NpJsonValue* entry = npj_autocomplete_entry(node);
        if (!entry) continue;
        out->arr.push_back(std::move(*entry));
        delete entry;
    }
    ok = true;
    return out;
}

static std::string npj_xml_escape_attr(const std::string& text) {
    std::string out;
    for (char c : text) {
        if (c == '&') out += "&amp;";
        else if (c == '<') out += "&lt;";
        else if (c == '>') out += "&gt;";
        else if (c == '"') out += "&quot;";
        else out.push_back(c);
    }
    return out;
}

static std::string npj_default_api_xml(const std::string& language, bool ignore_case, const NpJsonValue* items) {
    std::vector<std::string> lines;
    lines.push_back("<?xml version=\"1.0\" encoding=\"UTF-8\"?>");
    lines.push_back("<NotepadPlus>");
    lines.push_back("  <AutoComplete language=\"" + npj_xml_escape_attr(language) + "\" ignoreCase=\"" + (ignore_case ? std::string("yes") : std::string("no")) + "\">");
    if (items && items->type == NpJsonValue::J_ARR) {
        for (const auto& item : items->arr) {
            if (item.type != NpJsonValue::J_ARR || item.arr.size() < 4) continue;
            std::string name = item.arr[0].type == NpJsonValue::J_STR ? item.arr[0].str : "";
            const NpJsonValue& ret_v = item.arr[1];
            const NpJsonValue& descr_v = item.arr[2];
            const NpJsonValue& ovs_v = item.arr[3];
            bool ret_present = ret_v.type == NpJsonValue::J_STR;
            std::string ret = ret_present ? ret_v.str : "";
            std::string descr = descr_v.type == NpJsonValue::J_STR ? descr_v.str : "";
            bool is_func = ovs_v.type == NpJsonValue::J_ARR && !ovs_v.arr.empty() && ret_present;
            if (!is_func) {
                lines.push_back("    <KeyWord name=\"" + npj_xml_escape_attr(name) + "\" func=\"no\" />");
                continue;
            }
            lines.push_back("    <KeyWord name=\"" + npj_xml_escape_attr(name) + "\" func=\"yes\">");
            for (const auto& params : ovs_v.arr) {
                std::string attrs;
                if (!ret.empty()) attrs += " retVal=\"" + npj_xml_escape_attr(ret) + "\"";
                if (!descr.empty()) attrs += " descr=\"" + npj_xml_escape_attr(descr) + "\"";
                lines.push_back("      <Overload" + attrs + ">");
                if (params.type == NpJsonValue::J_ARR) {
                    for (const auto& p : params.arr) {
                        std::string pname = p.type == NpJsonValue::J_STR ? p.str : "";
                        lines.push_back("        <Param name=\"" + npj_xml_escape_attr(pname) + "\" />");
                    }
                }
                lines.push_back("      </Overload>");
            }
            lines.push_back("    </KeyWord>");
        }
    }
    lines.push_back("  </AutoComplete>");
    lines.push_back("</NotepadPlus>");
    lines.push_back("");
    std::string out;
    for (size_t i = 0; i < lines.size(); i++) {
        if (i) out.push_back('\n');
        out += lines[i];
    }
    return out;
}

EXPORT int np_autocomplete_ensure_defaults(const char* api_dir, void* specs_doc) {
    if (!api_dir || !specs_doc) return 0;
    NpJsonValue* specs = (NpJsonValue*)specs_doc;
    if (specs->type != NpJsonValue::J_OBJ) return 0;
    int created = 0;
    try {
        fs::path dir = fs::u8path(api_dir);
        std::error_code ec;
        fs::create_directories(dir, ec);
        for (const auto& filename : specs->keys) {
            auto it = specs->obj.find(filename);
            if (it == specs->obj.end() || it->second.type != NpJsonValue::J_ARR) continue;
            fs::path path = dir / fs::u8path(filename);
            if (fs::is_regular_file(path, ec)) continue;
            const auto& def = it->second.arr;
            if (def.size() < 3) continue;
            std::string language = def[0].type == NpJsonValue::J_STR ? def[0].str : "";
            bool ignore_case = def[1].type == NpJsonValue::J_BOOL ? def[1].b : false;
            std::string xml = npj_default_api_xml(language, ignore_case, &def[2]);
            if (npj_write_atomic_bytes(path.u8string(), xml)) created++;
        }
    } catch (...) {}
    return created;
}

EXPORT void* np_autocomplete_load_dir(const char* api_dir, void* specs_doc) {
    if (!api_dir) return nullptr;
    if (specs_doc) np_autocomplete_ensure_defaults(api_dir, specs_doc);
    NpJsonValue* by_lang = npj_new(NpJsonValue::J_OBJ);
    NpJsonValue errors;
    errors.type = NpJsonValue::J_ARR;
    int files_loaded = 0;
    std::unordered_map<std::string, NpJsonValue*> buckets;
    try {
        fs::path dir = fs::u8path(api_dir);
        std::error_code ec;
        std::vector<std::string> names;
        if (fs::is_directory(dir, ec)) {
            for (auto& de : fs::directory_iterator(dir, ec)) {
                if (ec) break;
                if (!de.is_regular_file()) continue;
                std::string fn = de.path().filename().u8string();
                std::string low = npj_ascii_lower(fn);
                if (low.size() < 4 || low.substr(low.size() - 4) != ".xml") continue;
                names.push_back(fn);
            }
        }
        std::stable_sort(names.begin(), names.end(), [](const std::string& a, const std::string& b) {
            return npj_ascii_lower(a) < npj_ascii_lower(b);
        });
        for (const auto& fname : names) {
            fs::path fp = dir / fs::u8path(fname);
            bool ok = false;
            NpJsonValue* parsed = npj_parse_autocomplete_file(fp.u8string(), ok);
            if (!ok || !parsed) {
                if (parsed) delete parsed;
                NpJsonValue ev; ev.type = NpJsonValue::J_STR; ev.str = fname + ": invalid XML";
                errors.arr.push_back(std::move(ev));
                continue;
            }
            files_loaded++;
            for (const auto& entry : parsed->arr) {
                const NpJsonValue* lang_v = npj_obj_get(&entry, "language");
                if (!lang_v || lang_v->type != NpJsonValue::J_STR) continue;
                std::string lang = lang_v->str;
                std::string key = npj_ascii_lower(lang);
                auto bit = buckets.find(key);
                NpJsonValue* bucket = nullptr;
                if (bit == buckets.end()) {
                    NpJsonValue b;
                    b.type = NpJsonValue::J_OBJ;
                    NpJsonValue lang_copy; lang_copy.type = NpJsonValue::J_STR; lang_copy.str = lang;
                    npj_obj_set(b, "language", std::move(lang_copy));
                    const NpJsonValue* ie = npj_obj_get(&entry, "ignore_case");
                    NpJsonValue ic; ic.type = NpJsonValue::J_BOOL; ic.b = ie && ie->type == NpJsonValue::J_BOOL && ie->b;
                    npj_obj_set(b, "ignore_case", std::move(ic));
                    NpJsonValue syms; syms.type = NpJsonValue::J_OBJ;
                    npj_obj_set(b, "symbols", std::move(syms));
                    NpJsonValue fold; fold.type = NpJsonValue::J_OBJ;
                    npj_obj_set(b, "by_fold", std::move(fold));
                    if (!by_lang->obj.count(key)) by_lang->keys.push_back(key);
                    by_lang->obj[key] = std::move(b);
                    bucket = &by_lang->obj[key];
                    buckets[key] = bucket;
                } else {
                    bucket = bit->second;
                    const NpJsonValue* ie = npj_obj_get(&entry, "ignore_case");
                    bool cur = bucket->obj["ignore_case"].type == NpJsonValue::J_BOOL && bucket->obj["ignore_case"].b;
                    bucket->obj["ignore_case"].type = NpJsonValue::J_BOOL;
                    bucket->obj["ignore_case"].b = cur || (ie && ie->type == NpJsonValue::J_BOOL && ie->b);
                }
                NpJsonValue* bucket_syms = &bucket->obj["symbols"];
                const NpJsonValue* entry_syms = npj_obj_get(&entry, "symbols");
                if (!entry_syms || entry_syms->type != NpJsonValue::J_OBJ) continue;
                for (const auto& sname : entry_syms->keys) {
                    auto sit = entry_syms->obj.find(sname);
                    if (sit == entry_syms->obj.end()) continue;
                    const NpJsonValue& sym = sit->second;
                    auto pit = bucket_syms->obj.find(sname);
                    if (pit != bucket_syms->obj.end()) {
                        NpJsonValue* prev = &pit->second;
                        const NpJsonValue* prev_ovs = npj_obj_get(prev, "overloads");
                        if (prev_ovs && prev_ovs->type == NpJsonValue::J_ARR && !prev_ovs->arr.empty()) {
                            NpJsonValue* povs = &prev->obj["overloads"];
                            NpJsonValue* psigs = &prev->obj["signatures"];
                            const NpJsonValue* so = npj_obj_get(&sym, "overloads");
                            const NpJsonValue* ss = npj_obj_get(&sym, "signatures");
                            if (so && so->type == NpJsonValue::J_ARR) {
                                for (const auto& item : so->arr) {
                                    NpJsonValue* c = npj_clone(item);
                                    povs->arr.push_back(std::move(*c));
                                    delete c;
                                }
                            }
                            if (ss && ss->type == NpJsonValue::J_ARR) {
                                for (const auto& item : ss->arr) {
                                    NpJsonValue* c = npj_clone(item);
                                    psigs->arr.push_back(std::move(*c));
                                    delete c;
                                }
                            }
                            const NpJsonValue* pf = npj_obj_get(prev, "func");
                            const NpJsonValue* nf = npj_obj_get(&sym, "func");
                            bool pfv = pf && pf->type == NpJsonValue::J_BOOL && pf->b;
                            bool nfv = nf && nf->type == NpJsonValue::J_BOOL && nf->b;
                            prev->obj["func"].type = NpJsonValue::J_BOOL;
                            prev->obj["func"].b = pfv || nfv;
                            continue;
                        }
                    }
                    NpJsonValue* c = npj_clone(sym);
                    if (!bucket_syms->obj.count(sname)) bucket_syms->keys.push_back(sname);
                    bucket_syms->obj[sname] = std::move(*c);
                    delete c;
                }
            }
            delete parsed;
        }
        for (const auto& key : by_lang->keys) {
            NpJsonValue* bucket = &by_lang->obj[key];
            NpJsonValue fold;
            fold.type = NpJsonValue::J_OBJ;
            const NpJsonValue* syms = npj_obj_get(bucket, "symbols");
            if (syms && syms->type == NpJsonValue::J_OBJ) {
                for (const auto& sname : syms->keys) {
                    auto sit = syms->obj.find(sname);
                    if (sit == syms->obj.end()) continue;
                    std::string fkey = npj_ascii_lower(sname);
                    if (!fold.obj.count(fkey)) fold.keys.push_back(fkey);
                    NpJsonValue* c = npj_clone(sit->second);
                    fold.obj[fkey] = std::move(*c);
                    delete c;
                }
            }
            bucket->obj["by_fold"] = std::move(fold);
        }
    } catch (...) {}
    NpJsonValue* res = npj_new(NpJsonValue::J_OBJ);
    NpJsonValue dir_v; dir_v.type = NpJsonValue::J_STR; dir_v.str = api_dir;
    npj_obj_set(*res, "dir", std::move(dir_v));
    npj_obj_set(*res, "by_lang", std::move(*by_lang));
    delete by_lang;
    npj_obj_set(*res, "errors", std::move(errors));
    NpJsonValue fl; fl.type = NpJsonValue::J_NUM; fl.is_int = true; fl.i64 = files_loaded; fl.num = files_loaded;
    npj_obj_set(*res, "files_loaded", std::move(fl));
    return res;
}

struct NpSha1 {
    uint32_t h[5];
    uint64_t total;
    unsigned char buf[64];
    size_t idx;
};

static uint32_t npj_rol(uint32_t v, int n) { return (v << n) | (v >> (32 - n)); }

static void npj_sha1_init(NpSha1& c) {
    c.h[0] = 0x67452301u; c.h[1] = 0xEFCDAB89u; c.h[2] = 0x98BADCFEu;
    c.h[3] = 0x10325476u; c.h[4] = 0xC3D2E1F0u;
    c.total = 0; c.idx = 0;
}

static void npj_sha1_block(NpSha1& c, const unsigned char* p) {
    uint32_t w[80];
    for (int i = 0; i < 16; i++) {
        w[i] = ((uint32_t)p[i * 4] << 24) | ((uint32_t)p[i * 4 + 1] << 16) |
               ((uint32_t)p[i * 4 + 2] << 8) | (uint32_t)p[i * 4 + 3];
    }
    for (int i = 16; i < 80; i++) w[i] = npj_rol(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
    uint32_t a = c.h[0], b = c.h[1], d = c.h[2], e = c.h[3], f = c.h[4];
    for (int i = 0; i < 80; i++) {
        uint32_t k, t;
        if (i < 20) { t = (b & d) | ((~b) & e); k = 0x5A827999u; }
        else if (i < 40) { t = b ^ d ^ e; k = 0x6ED9EBA1u; }
        else if (i < 60) { t = (b & d) | (b & e) | (d & e); k = 0x8F1BBCDCu; }
        else { t = b ^ d ^ e; k = 0xCA62C1D6u; }
        uint32_t temp = npj_rol(a, 5) + t + f + k + w[i];
        f = e; e = d; d = npj_rol(b, 30); b = a; a = temp;
    }
    c.h[0] += a; c.h[1] += b; c.h[2] += d; c.h[3] += e; c.h[4] += f;
}

static void npj_sha1_update(NpSha1& c, const unsigned char* data, size_t len) {
    c.total += len;
    size_t i = 0;
    while (i < len) {
        size_t take = std::min(len - i, 64 - c.idx);
        memcpy(c.buf + c.idx, data + i, take);
        c.idx += take;
        i += take;
        if (c.idx == 64) { npj_sha1_block(c, c.buf); c.idx = 0; }
    }
}

static std::string npj_sha1_hex(const std::string& data) {
    NpSha1 c;
    npj_sha1_init(c);
    npj_sha1_update(c, (const unsigned char*)data.data(), data.size());
    uint64_t bits = c.total * 8;
    unsigned char pad = 0x80;
    npj_sha1_update(c, &pad, 1);
    unsigned char zero = 0;
    while (c.idx != 56) npj_sha1_update(c, &zero, 1);
    unsigned char len_be[8];
    for (int i = 0; i < 8; i++) len_be[i] = (unsigned char)(bits >> (56 - i * 8));
    npj_sha1_update(c, len_be, 8);
    static const char* hex = "0123456789abcdef";
    std::string out;
    out.reserve(40);
    for (int i = 0; i < 5; i++) {
        for (int j = 3; j >= 0; j--) {
            unsigned char b = (unsigned char)(c.h[i] >> (j * 8));
            out.push_back(hex[b >> 4]);
            out.push_back(hex[b & 15]);
        }
    }
    return out;
}

static bool npj_safe_basename(const std::string& s) {
    if (s.empty() || s == "." || s == "..") return false;
    for (char c : s) {
        if (c == '/' || c == '\\' || c == ':' || c == '\0') return false;
    }
    return true;
}

static uint64_t npj_now_ms() {
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER li;
    li.LowPart = ft.dwLowDateTime;
    li.HighPart = ft.dwHighDateTime;
    return (uint64_t)(li.QuadPart - 116444736000000000ULL) / 10000ULL;
}

static double npj_now_seconds() {
    return (double)npj_now_ms() / 1000.0;
}

static std::string npj_unique_id() {
    static volatile LONG64 counter = 0;
    LONG64 c = InterlockedIncrement64(&counter);
    uint64_t ms = npj_now_ms();
    uint64_t mix = (uint64_t)ms * 2654435761ULL ^ ((uint64_t)c * 40503ULL) ^ (uint64_t)GetCurrentProcessId();
    char buf[32];
    snprintf(buf, sizeof(buf), "%llu_%08llx", (unsigned long long)ms, (unsigned long long)(mix & 0xFFFFFFFFULL));
    return buf;
}

static NpJsonValue* npj_history_load_index_arr(const std::string& doc_dir) {
    NpJsonValue* out = npj_new(NpJsonValue::J_ARR);
    std::string data;
    fs::path p = fs::u8path(doc_dir) / "index.json";
    if (!npj_read_file_bytes(p.u8string(), data)) return out;
    NpJsonValue root;
    if (!npj_parse_doc(data, root) || root.type != NpJsonValue::J_ARR) return out;
    for (const auto& item : root.arr) {
        if (item.type != NpJsonValue::J_OBJ) continue;
        NpJsonValue* c = npj_clone(item);
        out->arr.push_back(std::move(*c));
        delete c;
    }
    return out;
}

static bool npj_history_save_index_arr(const std::string& doc_dir, const NpJsonValue* entries) {
    if (!entries || entries->type != NpJsonValue::J_ARR) return false;
    try {
        fs::path dir = fs::u8path(doc_dir);
        std::error_code ec;
        fs::create_directories(dir, ec);
        std::unordered_set<std::string> keep;
        for (const auto& e : entries->arr) {
            if (e.type != NpJsonValue::J_OBJ) continue;
            const NpJsonValue* f = npj_obj_get(&e, "file");
            if (f && f->type == NpJsonValue::J_STR && !f->str.empty()) keep.insert(f->str);
        }
        std::string text = npj_dump(*entries, 2);
        if (!npj_write_atomic_bytes((dir / "index.json").u8string(), text)) return false;
        for (auto& de : fs::directory_iterator(dir, ec)) {
            if (ec) break;
            if (!de.is_regular_file()) continue;
            std::string fn = de.path().filename().u8string();
            if (fn == "index.json") continue;
            std::string low = npj_ascii_lower(fn);
            if (low.size() < 4 || low.substr(low.size() - 4) != ".txt") continue;
            if (keep.count(fn)) continue;
            std::error_code rec;
            fs::remove(de.path(), rec);
        }
        return true;
    } catch (...) {
        return false;
    }
}

EXPORT char* np_doc_key_for_path(const char* path, int* out_len) {
    if (!path) return dup_string("file_" + npj_sha1_hex(""), out_len);
    std::wstring input;
    try {
        fs::path p = fs::u8path(path);
        input = fs::absolute(p).lexically_normal().wstring();
    } catch (...) {
        return dup_string("file_" + npj_sha1_hex(path), out_len);
    }
    for (auto& c : input) if (c == L'/') c = L'\\';
    int n = WideCharToMultiByte(CP_UTF8, 0, input.c_str(), (int)input.size(), NULL, 0, NULL, NULL);
    std::string norm(n > 0 ? n : 0, '\0');
    if (n > 0) WideCharToMultiByte(CP_UTF8, 0, input.c_str(), (int)input.size(), &norm[0], n, NULL, NULL);
    norm = npj_ascii_lower(norm);
    return dup_string("file_" + npj_sha1_hex(norm), out_len);
}

EXPORT int np_autosave_put(const char* dir, const char* doc_id, const char* content, int len) {
    if (!dir || !doc_id || len < 0) return -1;
    std::string id(doc_id);
    if (!npj_safe_basename(id)) return -1;
    std::string data;
    if (content && len > 0) data.assign(content, (size_t)len);
    try {
        fs::path d = fs::u8path(dir);
        std::error_code ec;
        fs::create_directories(d, ec);
        fs::path path = d / fs::u8path(id + ".txt");
        std::string existing;
        if (npj_read_file_bytes(path.u8string(), existing) && existing == data) return 0;
        if (!npj_write_atomic_bytes(path.u8string(), data)) return -1;
        return 1;
    } catch (...) { return -1; }
}

EXPORT int np_autosave_clear(const char* dir) {
    if (!dir) return 0;
    try {
        fs::path d = fs::u8path(dir);
        std::error_code ec;
        if (!fs::is_directory(d, ec)) return 1;
        for (auto& de : fs::directory_iterator(d, ec)) {
            if (ec) break;
            std::error_code rec;
            fs::remove(de.path(), rec);
        }
        fs::remove(d, ec);
        return 1;
    } catch (...) { return 0; }
}

EXPORT int np_autosave_commit(const char* dir, void* entries_doc) {
    if (!dir || !entries_doc) return 0;
    NpJsonValue* entries = (NpJsonValue*)entries_doc;
    if (entries->type != NpJsonValue::J_ARR) return 0;
    if (entries->arr.empty()) {
        np_autosave_clear(dir);
        return 0;
    }
    try {
        fs::path d = fs::u8path(dir);
        std::error_code ec;
        fs::create_directories(d, ec);
        std::unordered_set<std::string> live;
        for (const auto& e : entries->arr) {
            const NpJsonValue* f = npj_obj_get(&e, "content_file");
            if (f && f->type == NpJsonValue::J_STR) live.insert(f->str);
        }
        if (fs::is_directory(d, ec)) {
            for (auto& de : fs::directory_iterator(d, ec)) {
                if (ec) break;
                if (!de.is_regular_file()) continue;
                std::string fn = de.path().filename().u8string();
                if (fn == "manifest.json") continue;
                std::string low = npj_ascii_lower(fn);
                if (low.size() < 4 || low.substr(low.size() - 4) != ".txt") continue;
                if (live.count(fn)) continue;
                std::error_code rec;
                fs::remove(de.path(), rec);
            }
        }
        NpJsonValue manifest;
        manifest.type = NpJsonValue::J_OBJ;
        NpJsonValue ver; ver.type = NpJsonValue::J_NUM; ver.is_int = true; ver.i64 = 1; ver.num = 1;
        npj_obj_set(manifest, "version", std::move(ver));
        NpJsonValue ts; ts.type = NpJsonValue::J_NUM; ts.num = npj_now_seconds();
        npj_obj_set(manifest, "timestamp", std::move(ts));
        NpJsonValue tabs_v;
        tabs_v.type = NpJsonValue::J_ARR;
        for (const auto& e : entries->arr) {
            NpJsonValue* c = npj_clone(e);
            tabs_v.arr.push_back(std::move(*c));
            delete c;
        }
        npj_obj_set(manifest, "tabs", std::move(tabs_v));
        if (!npj_write_atomic_bytes((d / "manifest.json").u8string(), npj_dump(manifest, 2))) return 0;
        return (int)entries->arr.size();
    } catch (...) { return 0; }
}

EXPORT void* np_autosave_read_manifest(const char* dir) {
    if (!dir) return nullptr;
    try {
        fs::path p = fs::u8path(dir) / "manifest.json";
        std::string data;
        if (!npj_read_file_bytes(p.u8string(), data)) return nullptr;
        NpJsonValue* root = new NpJsonValue();
        if (!npj_parse_doc(data, *root)) { delete root; return nullptr; }
        return root;
    } catch (...) { return nullptr; }
}

EXPORT char* np_autosave_read_content(const char* dir, const char* filename, int* out_len) {
    if (out_len) *out_len = 0;
    if (!dir || !filename || !npj_safe_basename(filename)) return nullptr;
    try {
        fs::path p = fs::u8path(dir) / fs::u8path(filename);
        std::string data;
        if (!npj_read_file_bytes(p.u8string(), data)) return nullptr;
        return dup_string(data, out_len);
    } catch (...) { return nullptr; }
}

EXPORT int np_autosave_remove_entry(const char* dir, const char* doc_id) {
    if (!dir || !doc_id || !npj_safe_basename(doc_id)) return 0;
    try {
        fs::path d = fs::u8path(dir);
        fs::path mp = d / "manifest.json";
        std::string data;
        if (!npj_read_file_bytes(mp.u8string(), data)) return 0;
        NpJsonValue root;
        if (!npj_parse_doc(data, root) || root.type != NpJsonValue::J_OBJ) return 0;
        const NpJsonValue* tabs = npj_obj_get(&root, "tabs");
        if (!tabs || tabs->type != NpJsonValue::J_ARR) return 0;
        NpJsonValue kept;
        kept.type = NpJsonValue::J_ARR;
        bool changed = false;
        for (const auto& e : tabs->arr) {
            if (e.type == NpJsonValue::J_OBJ) {
                const NpJsonValue* did = npj_obj_get(&e, "doc_id");
                if (did && did->type == NpJsonValue::J_STR && did->str == doc_id) {
                    changed = true;
                    continue;
                }
            }
            NpJsonValue* c = npj_clone(e);
            kept.arr.push_back(std::move(*c));
            delete c;
        }
        if (!changed) return 0;
        std::error_code ec;
        fs::remove(d / fs::u8path(std::string(doc_id) + ".txt"), ec);
        if (kept.arr.empty()) {
            np_autosave_clear(dir);
            return 1;
        }
        NpJsonValue manifest;
        manifest.type = NpJsonValue::J_OBJ;
        NpJsonValue ver; ver.type = NpJsonValue::J_NUM; ver.is_int = true; ver.i64 = 1; ver.num = 1;
        npj_obj_set(manifest, "version", std::move(ver));
        NpJsonValue ts; ts.type = NpJsonValue::J_NUM; ts.num = npj_now_seconds();
        npj_obj_set(manifest, "timestamp", std::move(ts));
        npj_obj_set(manifest, "tabs", std::move(kept));
        return npj_write_atomic_bytes(mp.u8string(), npj_dump(manifest, 2)) ? 1 : 0;
    } catch (...) { return 0; }
}

EXPORT void* np_history_load_index(const char* doc_dir) {
    if (!doc_dir) return npj_new(NpJsonValue::J_ARR);
    try { return npj_history_load_index_arr(doc_dir); }
    catch (...) { return npj_new(NpJsonValue::J_ARR); }
}

EXPORT int np_history_save_index(const char* doc_dir, void* entries_doc) {
    if (!doc_dir || !entries_doc) return 0;
    return npj_history_save_index_arr(doc_dir, (NpJsonValue*)entries_doc) ? 1 : 0;
}

EXPORT void* np_history_snapshot(const char* doc_dir, const char* content, int len, const char* label, int limit) {
    if (!doc_dir || len < 0) return nullptr;
    std::string data;
    if (content && len > 0) data.assign(content, (size_t)len);
    try {
        fs::path d = fs::u8path(doc_dir);
        NpJsonValue* entries = npj_history_load_index_arr(doc_dir);
        std::string digest = npj_sha1_hex(data);
        if (!entries->arr.empty()) {
            const NpJsonValue* first = &entries->arr[0];
            const NpJsonValue* sha = npj_obj_get(first, "sha1");
            if (sha && sha->type == NpJsonValue::J_STR && sha->str == digest) {
                delete entries;
                return nullptr;
            }
        }
        std::error_code ec;
        fs::create_directories(d, ec);
        std::string sid = npj_unique_id();
        std::string fname = sid + ".txt";
        if (!npj_write_atomic_bytes((d / fname).u8string(), data)) {
            delete entries;
            return nullptr;
        }
        NpJsonValue entry;
        entry.type = NpJsonValue::J_OBJ;
        NpJsonValue idv; idv.type = NpJsonValue::J_STR; idv.str = sid;
        npj_obj_set(entry, "id", std::move(idv));
        NpJsonValue tsv; tsv.type = NpJsonValue::J_NUM; tsv.num = npj_now_seconds();
        npj_obj_set(entry, "ts", std::move(tsv));
        NpJsonValue lbv; lbv.type = NpJsonValue::J_STR; lbv.str = label ? std::string(label) : std::string();
        npj_obj_set(entry, "label", std::move(lbv));
        NpJsonValue shv; shv.type = NpJsonValue::J_STR; shv.str = digest;
        npj_obj_set(entry, "sha1", std::move(shv));
        long long chars = (long long)np_utf8_char_count(data);
        NpJsonValue chv; chv.type = NpJsonValue::J_NUM; chv.is_int = true; chv.i64 = chars; chv.num = (double)chars;
        npj_obj_set(entry, "chars", std::move(chv));
        NpJsonValue fnv; fnv.type = NpJsonValue::J_STR; fnv.str = fname;
        npj_obj_set(entry, "file", std::move(fnv));
        NpJsonValue updated;
        updated.type = NpJsonValue::J_ARR;
        NpJsonValue* ec_entry = npj_clone(entry);
        updated.arr.push_back(std::move(*ec_entry));
        delete ec_entry;
        for (const auto& e : entries->arr) {
            NpJsonValue* c = npj_clone(e);
            updated.arr.push_back(std::move(*c));
            delete c;
        }
        if (limit > 0 && (int)updated.arr.size() > limit) updated.arr.resize((size_t)limit);
        delete entries;
        if (!npj_history_save_index_arr(doc_dir, &updated)) return nullptr;
        return npj_clone(entry);
    } catch (...) { return nullptr; }
}

EXPORT char* np_history_read_snapshot(const char* doc_dir, const char* filename, int* out_len) {
    if (out_len) *out_len = 0;
    if (!doc_dir || !filename || !npj_safe_basename(filename)) return nullptr;
    try {
        fs::path p = fs::u8path(doc_dir) / fs::u8path(filename);
        std::string data;
        if (!npj_read_file_bytes(p.u8string(), data)) return nullptr;
        return dup_string(data, out_len);
    } catch (...) { return nullptr; }
}

static double npj_entry_ts(const NpJsonValue& e) {
    const NpJsonValue* v = npj_obj_get(&e, "ts");
    if (!v || v->type != NpJsonValue::J_NUM) return 0.0;
    return v->is_int ? (double)v->i64 : v->num;
}

EXPORT int np_history_migrate(const char* old_dir, const char* new_dir, int limit) {
    if (!old_dir || !new_dir) return 0;
    try {
        fs::path od = fs::u8path(old_dir);
        fs::path nd = fs::u8path(new_dir);
        std::error_code ec;
        if (!fs::is_directory(od, ec)) return 0;
        NpJsonValue* old_entries = npj_history_load_index_arr(old_dir);
        NpJsonValue* new_entries = npj_history_load_index_arr(new_dir);
        NpJsonValue merged;
        merged.type = NpJsonValue::J_ARR;
        std::unordered_set<std::string> seen;
        for (const auto& e : new_entries->arr) {
            const NpJsonValue* sha = npj_obj_get(&e, "sha1");
            if (sha && sha->type == NpJsonValue::J_STR && !sha->str.empty()) seen.insert(sha->str);
            NpJsonValue* c = npj_clone(e);
            merged.arr.push_back(std::move(*c));
            delete c;
        }
        fs::create_directories(nd, ec);
        for (const auto& e : old_entries->arr) {
            const NpJsonValue* sha = npj_obj_get(&e, "sha1");
            std::string sha_s = (sha && sha->type == NpJsonValue::J_STR) ? sha->str : "";
            if (!sha_s.empty() && seen.count(sha_s)) continue;
            const NpJsonValue* f = npj_obj_get(&e, "file");
            if (!f || f->type != NpJsonValue::J_STR || !npj_safe_basename(f->str)) continue;
            fs::path src = od / fs::u8path(f->str);
            if (!fs::is_regular_file(src, ec)) continue;
            std::string dst_name = npj_unique_id() + ".txt";
            fs::path dst = nd / fs::u8path(dst_name);
            std::string bytes;
            if (!npj_read_file_bytes(src.u8string(), bytes)) continue;
            if (!npj_write_atomic_bytes(dst.u8string(), bytes)) continue;
            NpJsonValue* ne = npj_clone(e);
            NpJsonValue fnv; fnv.type = NpJsonValue::J_STR; fnv.str = dst_name;
            ne->obj["file"] = std::move(fnv);
            merged.arr.push_back(std::move(*ne));
            delete ne;
            if (!sha_s.empty()) seen.insert(sha_s);
        }
        delete old_entries;
        delete new_entries;
        std::stable_sort(merged.arr.begin(), merged.arr.end(), [](const NpJsonValue& a, const NpJsonValue& b) {
            return npj_entry_ts(a) > npj_entry_ts(b);
        });
        if (limit > 0 && (int)merged.arr.size() > limit) merged.arr.resize((size_t)limit);
        npj_history_save_index_arr(new_dir, &merged);
        std::error_code rec;
        fs::remove_all(od, rec);
        return (int)merged.arr.size();
    } catch (...) { return 0; }
}

static std::vector<std::string> npj_doc_strings(void* doc) {
    std::vector<std::string> out;
    if (!doc) return out;
    NpJsonValue* arr = (NpJsonValue*)doc;
    if (arr->type != NpJsonValue::J_ARR) return out;
    for (const auto& it : arr->arr) out.push_back(npj_to_str(&it));
    return out;
}

static NpJsonValue* npj_cli_error(const std::string& msg) {
    NpJsonValue* res = npj_new(NpJsonValue::J_OBJ);
    NpJsonValue okv; okv.type = NpJsonValue::J_BOOL; okv.b = false;
    npj_obj_set(*res, "ok", std::move(okv));
    NpJsonValue ev; ev.type = NpJsonValue::J_STR; ev.str = msg;
    npj_obj_set(*res, "error", std::move(ev));
    return res;
}

static std::string npj_opt_key(const std::string& raw) {
    std::string name = raw.size() > 2 ? raw.substr(2) : raw;
    for (char& c : name) if (c == '-') c = '_';
    return name;
}

EXPORT void* np_cli_parse_spec(void* args_doc, void* value_doc, void* flag_doc) {
    std::vector<std::string> args = npj_doc_strings(args_doc);
    std::vector<std::string> value_opts = npj_doc_strings(value_doc);
    std::vector<std::string> flag_opts = npj_doc_strings(flag_doc);
    NpJsonValue opts;
    opts.type = NpJsonValue::J_OBJ;
    std::unordered_set<std::string> value_set, flag_set;
    for (const auto& name : value_opts) {
        value_set.insert(name);
        NpJsonValue nv; nv.type = NpJsonValue::J_NULL;
        npj_obj_set(opts, npj_opt_key(name), std::move(nv));
    }
    for (const auto& name : flag_opts) {
        flag_set.insert(name);
        NpJsonValue bv; bv.type = NpJsonValue::J_BOOL; bv.b = false;
        npj_obj_set(opts, npj_opt_key(name), std::move(bv));
    }
    NpJsonValue pos;
    pos.type = NpJsonValue::J_ARR;
    size_t i = 0;
    bool literal = false;
    while (i < args.size()) {
        const std::string& arg = args[i];
        if (literal) {
            NpJsonValue v; v.type = NpJsonValue::J_STR; v.str = arg;
            pos.arr.push_back(std::move(v));
            i++;
            continue;
        }
        if (arg == "--") { literal = true; i++; continue; }
        if (arg == "-h" || arg == "--help") {
            NpJsonValue hv; hv.type = NpJsonValue::J_BOOL; hv.b = true;
            npj_obj_set(opts, "_help", std::move(hv));
            i++;
            continue;
        }
        if (arg.rfind("--", 0) == 0) {
            std::string name, val;
            bool has_val = false;
            size_t eq = arg.find('=');
            if (eq != std::string::npos) {
                name = arg.substr(0, eq);
                val = arg.substr(eq + 1);
                has_val = true;
            } else {
                name = arg;
            }
            if (value_set.count(name)) {
                if (!has_val) {
                    if (i + 1 >= args.size()) {
                        return npj_cli_error(name + " requires a value");
                    }
                    val = args[++i];
                }
                NpJsonValue vv; vv.type = NpJsonValue::J_STR; vv.str = val;
                npj_obj_set(opts, npj_opt_key(name), std::move(vv));
            } else if (flag_set.count(name)) {
                if (has_val) return npj_cli_error(name + " does not take a value");
                NpJsonValue bv; bv.type = NpJsonValue::J_BOOL; bv.b = true;
                npj_obj_set(opts, npj_opt_key(name), std::move(bv));
            } else {
                return npj_cli_error("unknown option: " + name);
            }
        } else {
            NpJsonValue v; v.type = NpJsonValue::J_STR; v.str = arg;
            pos.arr.push_back(std::move(v));
        }
        i++;
    }
    NpJsonValue* res = npj_new(NpJsonValue::J_OBJ);
    NpJsonValue okv; okv.type = NpJsonValue::J_BOOL; okv.b = true;
    npj_obj_set(*res, "ok", std::move(okv));
    npj_obj_set(*res, "opts", std::move(opts));
    npj_obj_set(*res, "pos", std::move(pos));
    return res;
}

static bool npj_isfile(const std::string& path) {
    try {
        std::error_code ec;
        return fs::is_regular_file(fs::u8path(path), ec);
    } catch (...) { return false; }
}

static NpJsonValue* npj_cli_file_entry(const std::string& arg) {
    std::string path = arg;
    long long line = -1, col = -1;
    auto all_digits = [](const std::string& s) -> bool {
        if (s.empty()) return false;
        for (char c : s) if (c < '0' || c > '9') return false;
        return true;
    };
    size_t c2 = arg.rfind(':');
    if (c2 != std::string::npos && c2 > 0 && c2 + 1 < arg.size() && all_digits(arg.substr(c2 + 1))) {
        std::string left = arg.substr(0, c2);
        size_t c1 = left.rfind(':');
        if (c1 != std::string::npos && c1 > 0 && c1 + 1 < left.size() && all_digits(left.substr(c1 + 1))) {
            std::string p = left.substr(0, c1);
            if (!p.empty() && npj_isfile(p)) {
                path = p;
                try { line = std::stoll(left.substr(c1 + 1)); col = std::stoll(arg.substr(c2 + 1)); } catch (...) { line = -1; col = -1; path = arg; }
            }
        }
    }
    if (line < 0 && c2 != std::string::npos && c2 > 0 && c2 + 1 < arg.size() && all_digits(arg.substr(c2 + 1))) {
        std::string p = arg.substr(0, c2);
        if (!p.empty() && npj_isfile(p)) {
            path = p;
            try { line = std::stoll(arg.substr(c2 + 1)); col = 1; } catch (...) { line = -1; col = -1; path = arg; }
        }
    }
    NpJsonValue* entry = npj_new(NpJsonValue::J_OBJ);
    NpJsonValue pv; pv.type = NpJsonValue::J_STR; pv.str = path;
    npj_obj_set(*entry, "path", std::move(pv));
    if (line >= 0) {
        NpJsonValue lv; lv.type = NpJsonValue::J_NUM; lv.is_int = true; lv.i64 = line; lv.num = (double)line;
        npj_obj_set(*entry, "line", std::move(lv));
    } else {
        NpJsonValue lv; lv.type = NpJsonValue::J_NULL;
        npj_obj_set(*entry, "line", std::move(lv));
    }
    if (col >= 0) {
        NpJsonValue cv; cv.type = NpJsonValue::J_NUM; cv.is_int = true; cv.i64 = col; cv.num = (double)col;
        npj_obj_set(*entry, "col", std::move(cv));
    } else {
        NpJsonValue cv; cv.type = NpJsonValue::J_NULL;
        npj_obj_set(*entry, "col", std::move(cv));
    }
    return entry;
}

static bool npj_parse_positive_int(const std::string& raw, long long& out) {
    std::string s = npj_trim(raw);
    if (s.empty()) return false;
    char* end = nullptr;
    errno = 0;
    long long v = strtoll(s.c_str(), &end, 10);
    if (errno != 0 || end == s.c_str() || end != s.c_str() + s.size()) return false;
    if (v < 1) return false;
    out = v;
    return true;
}

EXPORT void* np_cli_parse_gui_args(void* args_doc) {
    std::vector<std::string> args = npj_doc_strings(args_doc);
    NpJsonValue opts;
    opts.type = NpJsonValue::J_OBJ;
    NpJsonValue action; action.type = NpJsonValue::J_STR; action.str = "";
    npj_obj_set(opts, "action", std::move(action));
    NpJsonValue files; files.type = NpJsonValue::J_ARR;
    npj_obj_set(opts, "files", std::move(files));
    NpJsonValue line_v; line_v.type = NpJsonValue::J_NULL;
    npj_obj_set(opts, "line", std::move(line_v));
    NpJsonValue col_v; col_v.type = NpJsonValue::J_NULL;
    npj_obj_set(opts, "col", std::move(col_v));
    NpJsonValue ro; ro.type = NpJsonValue::J_BOOL; ro.b = false;
    npj_obj_set(opts, "readonly", std::move(ro));
    NpJsonValue lang; lang.type = NpJsonValue::J_STR; lang.str = "";
    npj_obj_set(opts, "lang", std::move(lang));
    NpJsonValue restore; restore.type = NpJsonValue::J_BOOL; restore.b = true;
    npj_obj_set(opts, "restore", std::move(restore));
    long long gline = -1, gcol = -1;
    bool line_set = false, col_set = false;
    size_t i = 0;
    bool literal = false;
    auto make_ok = [&]() -> NpJsonValue* {
        NpJsonValue* res = npj_new(NpJsonValue::J_OBJ);
        NpJsonValue okv; okv.type = NpJsonValue::J_BOOL; okv.b = true;
        npj_obj_set(*res, "ok", std::move(okv));
        npj_obj_set(*res, "opts", std::move(opts));
        return res;
    };
    while (i < args.size()) {
        const std::string& arg = args[i];
        if (literal) {
            NpJsonValue* entry = npj_cli_file_entry(arg);
            opts.obj["files"].arr.push_back(std::move(*entry));
            delete entry;
            i++;
            continue;
        }
        if (arg == "--") { literal = true; i++; continue; }
        if (arg == "-h" || arg == "--help") {
            opts.obj["action"].type = NpJsonValue::J_STR;
            opts.obj["action"].str = "help";
            return make_ok();
        }
        if (arg == "--readonly") {
            opts.obj["readonly"].type = NpJsonValue::J_BOOL;
            opts.obj["readonly"].b = true;
        } else if (arg == "--no-restore") {
            opts.obj["restore"].type = NpJsonValue::J_BOOL;
            opts.obj["restore"].b = false;
        } else if (arg == "--line" || arg == "--col" || arg == "--lang" ||
                   arg.rfind("--line=", 0) == 0 || arg.rfind("--col=", 0) == 0 || arg.rfind("--lang=", 0) == 0) {
            std::string name, val;
            size_t eq = arg.find('=');
            if (eq != std::string::npos) {
                name = arg.substr(0, eq);
                val = arg.substr(eq + 1);
            } else {
                name = arg;
                if (i + 1 >= args.size()) return npj_cli_error(name + " requires a value");
                val = args[++i];
            }
            if (name == "--line" || name == "--col") {
                long long num = 0;
                if (!npj_parse_positive_int(val, num)) return npj_cli_error(name + " must be a positive integer");
                if (name == "--line") { gline = num; line_set = true; }
                else { gcol = num; col_set = true; }
            } else {
                bool blank = npj_trim(val).empty();
                if (blank) return npj_cli_error("--lang requires a non-empty value");
                opts.obj["lang"].type = NpJsonValue::J_STR;
                opts.obj["lang"].str = val;
            }
        } else if (!arg.empty() && arg[0] == '-' && arg != "-") {
            return npj_cli_error("unknown option: " + arg);
        } else {
            NpJsonValue* entry = npj_cli_file_entry(arg);
            opts.obj["files"].arr.push_back(std::move(*entry));
            delete entry;
        }
        i++;
    }
    if (line_set || col_set) {
        if (opts.obj["files"].arr.size() != 1) return npj_cli_error("--line/--col require exactly one file argument");
        NpJsonValue& entry = opts.obj["files"].arr[0];
        if (line_set) {
            entry.obj["line"].type = NpJsonValue::J_NUM;
            entry.obj["line"].is_int = true;
            entry.obj["line"].i64 = gline;
            entry.obj["line"].num = (double)gline;
        }
        if (col_set) {
            entry.obj["col"].type = NpJsonValue::J_NUM;
            entry.obj["col"].is_int = true;
            entry.obj["col"].i64 = gcol;
            entry.obj["col"].num = (double)gcol;
        }
        if (entry.obj["line"].type != NpJsonValue::J_NULL && entry.obj["col"].type == NpJsonValue::J_NULL) {
            entry.obj["col"].type = NpJsonValue::J_NUM;
            entry.obj["col"].is_int = true;
            entry.obj["col"].i64 = 1;
            entry.obj["col"].num = 1.0;
        }
    }
    return make_ok();
}

EXPORT char* np_cli_normalize_lang(const char* value, int* out_len) {
    std::string raw = value ? npj_trim(std::string(value)) : std::string();
    std::string low = npj_ascii_lower(raw);
    static const std::pair<const char*, const char*> aliases[] = {
        {"auto", ""}, {"auto (by file extension)", ""}, {"text_only", "text"}, {"text only", "text"},
        {"plain", "text"}, {"plaintext", "text"}, {"txt", "text"},
        {"c++", "cpp"}, {"cxx", "cpp"}, {"c#", "csharp"}, {"cs", "csharp"},
        {"js", "javascript"}, {"ts", "typescript"}, {"py", "python"}, {"rb", "ruby"},
        {"sh", "bash"}, {"zsh", "bash"}, {"ps1", "powershell"}, {"md", "markdown"},
        {"yml", "yaml"}, {"xml", "xml"}, {"html", "html"}, {"htm", "html"}
    };
    for (const auto& kv : aliases) {
        if (low == kv.first) return dup_string(kv.second, out_len);
    }
    static const char* popular[] = {
        "text","cpp","c","python","java","javascript","typescript",
        "go","rust","csharp","php","ruby","kotlin","swift",
        "html","xml","css","scss","json","yaml","toml","ini",
        "markdown","sql","bash","powershell","batch",
        "docker","make","cmake","diff","lua","perl","r",
        "verilog","systemverilog","vhdl","terraform","hcl"
    };
    for (const char* lex : popular) {
        if (low == npj_ascii_lower(lex)) return dup_string(lex, out_len);
    }
    return dup_string(raw, out_len);
}

static NpJsonValue np2_make_str(const std::string& s) {
    NpJsonValue v;
    v.type = NpJsonValue::J_STR;
    v.str = s;
    return v;
}

static NpJsonValue np2_make_int(long long x) {
    NpJsonValue v;
    v.type = NpJsonValue::J_NUM;
    v.is_int = true;
    v.i64 = x;
    v.num = (double)x;
    return v;
}

static NpJsonValue np2_make_bool(bool b) {
    NpJsonValue v;
    v.type = NpJsonValue::J_BOOL;
    v.b = b;
    return v;
}

static std::string np2_utf8_from_cp(uint32_t cp) {
    std::string out;
    if (cp < 0x80) out.push_back((char)cp);
    else if (cp < 0x800) {
        out.push_back((char)(0xC0 | (cp >> 6)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    } else if (cp < 0x10000) {
        out.push_back((char)(0xE0 | (cp >> 12)));
        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    } else {
        out.push_back((char)(0xF0 | (cp >> 18)));
        out.push_back((char)(0x80 | ((cp >> 12) & 0x3F)));
        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    }
    return out;
}

static bool np2_encode_text(const std::string& text, const std::string& encoding, std::string& out) {
    std::string enc = npj_ascii_lower(npj_trim(encoding));
    if (enc.empty() || enc == "utf-8" || enc == "utf8" || enc == "utf_8") {
        out = text;
        return true;
    }
    if (enc == "utf-8-sig" || enc == "utf_8_sig") {
        out = "\xEF\xBB\xBF" + text;
        return true;
    }
    bool utf16 = false;
    bool utf16_le = true;
    bool utf16_bom = false;
    if (enc == "utf-16" || enc == "utf16" || enc == "utf_16" || enc == "unicode") {
        utf16 = true;
        utf16_le = true;
        utf16_bom = true;
    } else if (enc == "utf-16-le" || enc == "utf-16le" || enc == "utf_16_le") {
        utf16 = true;
        utf16_le = true;
    } else if (enc == "utf-16-be" || enc == "utf-16be" || enc == "utf_16_be") {
        utf16 = true;
        utf16_le = false;
    }
    if (utf16) {
        std::wstring w = np_utf8_to_wide(text);
        out.clear();
        out.reserve((utf16_bom ? 2 : 0) + w.size() * 2);
        if (utf16_bom) {
            out.push_back(utf16_le ? (char)0xFF : (char)0xFE);
            out.push_back(utf16_le ? (char)0xFE : (char)0xFF);
        }
        for (wchar_t wc : w) {
            uint16_t u = (uint16_t)wc;
            if (utf16_le) {
                out.push_back((char)(u & 0xFF));
                out.push_back((char)((u >> 8) & 0xFF));
            } else {
                out.push_back((char)((u >> 8) & 0xFF));
                out.push_back((char)(u & 0xFF));
            }
        }
        return true;
    }
    UINT cp = 0;
    if (enc == "mbcs" || enc == "ansi" || enc == "system ansi" || enc == "system_ansi" || enc == "locale") cp = CP_ACP;
    else if (enc == "gbk" || enc == "gb2312" || enc == "gb_2312-80") cp = 936;
    else if (enc == "gb18030") cp = 54936;
    else if (enc == "big5" || enc == "big5-hkscs") cp = 950;
    else if (enc == "shift_jis" || enc == "shift-jis" || enc == "sjis") cp = 932;
    else if (enc == "euc-kr" || enc == "euc_kr" || enc == "euckr") cp = 949;
    else if (enc == "windows-1252" || enc == "cp1252") cp = 1252;
    else if (enc == "latin-1" || enc == "latin1" || enc == "iso-8859-1") cp = 28591;
    else if (enc == "ascii") cp = 20127;
    else if (enc.size() > 2 && enc.compare(0, 2, "cp") == 0) {
        long value = 0;
        bool digits_ok = true;
        for (size_t i = 2; i < enc.size(); i++) {
            if (enc[i] < '0' || enc[i] > '9') { digits_ok = false; break; }
            value = value * 10 + (enc[i] - '0');
            if (value > 65535) { digits_ok = false; break; }
        }
        if (!digits_ok || value <= 0) return false;
        cp = (UINT)value;
    } else {
        return false;
    }
    if (cp == 20127) {
        for (unsigned char c : text) if (c >= 0x80) return false;
    }
    std::wstring w = np_utf8_to_wide(text);
    if (!text.empty() && w.empty()) return false;
    if (w.empty()) {
        out.clear();
        return true;
    }
    int n = WideCharToMultiByte(cp, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return false;
    out.resize((size_t)n);
    WideCharToMultiByte(cp, 0, w.data(), (int)w.size(), &out[0], n, nullptr, nullptr);
    return true;
}

static bool np2_read_utf8_file(const std::string& path, std::string& out) {
    std::string data;
    if (!npj_read_file_bytes(path, data)) return false;
    if (data.size() >= 3 && (unsigned char)data[0] == 0xEF &&
        (unsigned char)data[1] == 0xBB && (unsigned char)data[2] == 0xBF) {
        data.erase(0, 3);
    }
    if (!is_valid_utf8(data)) return false;
    out.swap(data);
    return true;
}

static std::string np2_editor_text_for_eol(const std::string& text, const std::string& eol) {
    std::string lf;
    lf.reserve(text.size());
    for (size_t i = 0; i < text.size(); i++) {
        if (text[i] == '\r' && i + 1 < text.size() && text[i + 1] == '\n') continue;
        lf.push_back(text[i]);
    }
    if (npj_ascii_lower(npj_trim(eol)) != "crlf") return lf;
    std::string out;
    out.reserve(lf.size() + lf.size() / 16 + 16);
    for (char c : lf) {
        if (c == '\n') out.push_back('\r');
        out.push_back(c);
    }
    return out;
}

static void np2_replace_all_newlines(const std::string& text, std::string& out) {
    out.clear();
    out.reserve(text.size());
    for (size_t i = 0; i < text.size(); i++) {
        unsigned char c = (unsigned char)text[i];
        if (c == '\r') {
            if (i + 1 < text.size() && text[i + 1] == '\n') i++;
            out.push_back('\n');
        } else {
            out.push_back((char)c);
        }
    }
}

EXPORT int np_fs_write_text(const char* path, const char* text, int len, const char* encoding) {
    if (!path || !*path || len < 0 || (!text && len > 0)) return 0;
    std::string utf8(text ? text : "", (size_t)len);
    std::string encoded;
    if (!np2_encode_text(utf8, encoding ? encoding : "", encoded)) return 0;
    return npj_write_atomic_bytes(path, encoded) ? 1 : 0;
}

EXPORT int np_fs_save_editor_text(const char* path, const char* text, int len, const char* encoding, const char* eol) {
    if (!path || !*path || len < 0 || (!text && len > 0)) return 0;
    std::string live(text ? text : "", (size_t)len);
    std::string converted = np2_editor_text_for_eol(live, eol ? eol : "LF");
    std::string encoded;
    if (!np2_encode_text(converted, encoding ? encoding : "utf-8", encoded)) return 0;
    return npj_write_atomic_bytes(path, encoded) ? 1 : 0;
}

EXPORT int np_fs_append_text(const char* path, const char* text, int len) {
    if (!path || !*path || len < 0 || (!text && len > 0)) return 0;
    try {
        fs::path p = fs::u8path(path);
        if (p.has_parent_path()) fs::create_directories(p.parent_path());
        std::ofstream f(p, std::ios::binary | std::ios::app);
        if (!f) return 0;
        if (len > 0) f.write(text, len);
        return f.good() ? 1 : 0;
    } catch (...) {
        return 0;
    }
}

EXPORT char* np_fs_read_text_utf8(const char* path, int* out_len) {
    if (out_len) *out_len = 0;
    if (!path) return nullptr;
    std::string text;
    if (!np2_read_utf8_file(path, text)) return nullptr;
    return dup_string(text, out_len);
}

EXPORT int np_macro_save_file(void* handle, const char* path) {
    if (!handle || !path || !*path) return 0;
    auto* rec = (NpMacroRecorder*)handle;
    std::string json = np_macro_ops_to_json(rec->ops);
    return npj_write_atomic_bytes(path, json) ? 1 : 0;
}

EXPORT int np_macro_load_file(void* handle, const char* path) {
    if (!handle || !path || !*path) return 0;
    auto* rec = (NpMacroRecorder*)handle;
    std::string data;
    if (!npj_read_file_bytes(path, data)) return -1;
    if (data.size() >= 3 && (unsigned char)data[0] == 0xEF &&
        (unsigned char)data[1] == 0xBB && (unsigned char)data[2] == 0xBF) {
        data.erase(0, 3);
    }
    if (!is_valid_utf8(data)) {
        rec->ops.clear();
        return 0;
    }
    bool ok = false;
    std::vector<NpMacroOp> ops = np_macro_ops_from_json(data, &ok);
    if (!ok) {
        rec->ops.clear();
        return 0;
    }
    rec->ops = std::move(ops);
    np_macro_compress_ops(rec->ops);
    return 1;
}

EXPORT char* np_plugin_scan(const char* base_dir) {
    NpJsonValue arr;
    arr.type = NpJsonValue::J_ARR;
    if (base_dir && *base_dir) {
        try {
            fs::path base = fs::u8path(base_dir);
            std::error_code ec;
            if (fs::is_directory(base, ec)) {
                std::vector<std::pair<std::string, std::string>> items;
                fs::directory_iterator it(base, fs::directory_options::skip_permission_denied, ec), end;
                for (; it != end; it.increment(ec)) {
                    if (ec) { ec.clear(); continue; }
                    std::error_code e2;
                    if (!it->is_directory(e2)) continue;
                    fs::path pj = it->path() / fs::u8path("plugin.json");
                    if (!fs::is_regular_file(pj, e2)) continue;
                    std::string name = np_wide_to_utf8(it->path().filename().wstring());
                    std::string full = np_wide_to_utf8(it->path().wstring());
                    items.push_back(std::make_pair(name, full));
                }
                std::sort(items.begin(), items.end(),
                          [](const std::pair<std::string, std::string>& a,
                             const std::pair<std::string, std::string>& b) {
                              return a.first < b.first;
                          });
                for (const auto& item : items) {
                    NpJsonValue s;
                    s.type = NpJsonValue::J_STR;
                    s.str = item.second;
                    arr.arr.push_back(std::move(s));
                }
            }
        } catch (...) {}
    }
    return dup_string(npj_dump(arr, -1), nullptr);
}

static bool np2_plugin_id_valid(const std::string& id) {
    if (id.empty() || id.size() > 64) return false;
    for (char c : id) {
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
            (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-') continue;
        return false;
    }
    return true;
}

static bool np2_plugin_int_value(const NpJsonValue* v, long long& out) {
    if (!v) {
        out = 1;
        return true;
    }
    if (v->type == NpJsonValue::J_NULL) return false;
    if (v->type == NpJsonValue::J_BOOL) {
        out = v->b ? 1 : 0;
        return true;
    }
    if (v->type == NpJsonValue::J_NUM) {
        if (v->is_int) {
            out = v->i64;
            return true;
        }
        if (!std::isfinite(v->num)) return false;
        out = (long long)v->num;
        return true;
    }
    if (v->type == NpJsonValue::J_STR) {
        std::string s = npj_trim(v->str);
        if (s.empty()) return false;
        char* end = nullptr;
        errno = 0;
        long long val = strtoll(s.c_str(), &end, 10);
        if (errno != 0 || end == s.c_str() || *end != '\0') return false;
        out = val;
        return true;
    }
    return false;
}

static char* np2_plugin_error(const std::string& msg) {
    NpJsonValue res;
    res.type = NpJsonValue::J_OBJ;
    npj_obj_set(res, "ok", np2_make_bool(false));
    npj_obj_set(res, "error", np2_make_str(msg));
    return dup_string(npj_dump(res, -1), nullptr);
}

EXPORT char* np_plugin_manifest_load(const char* folder, int host_api_version) {
    if (!folder) return dup_string("null", nullptr);
    fs::path path;
    try {
        path = fs::u8path(folder) / fs::u8path("plugin.json");
        std::error_code ec;
        if (!fs::is_regular_file(path, ec)) return dup_string("null", nullptr);
    } catch (...) {
        return dup_string("null", nullptr);
    }
    std::string raw;
    if (!npj_read_file_bytes(np_wide_to_utf8(path.wstring()), raw)) {
        return np2_plugin_error("plugin.json must be a JSON object");
    }
    if (raw.size() >= 3 && (unsigned char)raw[0] == 0xEF &&
        (unsigned char)raw[1] == 0xBB && (unsigned char)raw[2] == 0xBF) {
        raw.erase(0, 3);
    }
    NpJsonValue root;
    if (!npj_parse_doc(raw, root) || root.type != NpJsonValue::J_OBJ) {
        return np2_plugin_error("plugin.json must be a JSON object");
    }
    const NpJsonValue* vid = npj_obj_get(&root, "id");
    std::string pid = npj_trim(vid ? npj_to_str(vid) : std::string());
    if (!np2_plugin_id_valid(pid)) return np2_plugin_error("invalid or missing plugin id");
    const NpJsonValue* ventry = npj_obj_get(&root, "entry");
    std::string entry = npj_trim(ventry ? npj_to_str(ventry) : std::string("main.py"));
    if (entry.empty()) return np2_plugin_error("missing entry");
    const NpJsonValue* vversion = npj_obj_get(&root, "api_version");
    long long version = 1;
    if (!np2_plugin_int_value(vversion, version)) return np2_plugin_error("invalid api_version");
    if (version > (long long)host_api_version) {
        char buf[128];
        snprintf(buf, sizeof(buf), "requires plugin API v%lld (host supports v%d)", version, host_api_version);
        return np2_plugin_error(buf);
    }
    const NpJsonValue* vname = npj_obj_get(&root, "name");
    std::string name = (vname && npj_truthy(vname)) ? npj_trim(npj_to_str(vname)) : pid;
    npj_obj_set(root, "id", np2_make_str(pid));
    npj_obj_set(root, "name", np2_make_str(name));
    npj_obj_set(root, "entry", np2_make_str(entry));
    npj_obj_set(root, "api_version", np2_make_int(version));
    npj_obj_set(root, "folder", np2_make_str(folder));
    NpJsonValue res;
    res.type = NpJsonValue::J_OBJ;
    npj_obj_set(res, "ok", np2_make_bool(true));
    npj_obj_set(res, "manifest", std::move(root));
    return dup_string(npj_dump(res, -1), nullptr);
}

EXPORT char* np_plugin_module_name(const char* pid, int* out_len) {
    std::wstring w = np_utf8_to_wide(pid ? pid : "");
    std::string out = "litenotepad_plugin_";
    for (wchar_t wc : w) {
        if ((wc >= L'A' && wc <= L'Z') || (wc >= L'a' && wc <= L'z') ||
            (wc >= L'0' && wc <= L'9') || wc == L'_') {
            out.push_back((char)wc);
        } else {
            out.push_back('_');
        }
    }
    return dup_string(out, out_len);
}

static void np2_sanitize_style_item(const NpJsonValue* item, NpJsonValue& out) {
    out = NpJsonValue();
    out.type = NpJsonValue::J_OBJ;
    if (!item || item->type != NpJsonValue::J_OBJ) return;
    const NpJsonValue* vcolor = npj_obj_get(item, "color");
    if (vcolor && vcolor->type == NpJsonValue::J_STR) {
        std::string color = npj_trim(vcolor->str);
        if (!color.empty()) npj_obj_set(out, "color", np2_make_str(color));
    }
    const NpJsonValue* vbold = npj_obj_get(item, "bold");
    if (vbold && vbold->type == NpJsonValue::J_BOOL) npj_obj_set(out, "bold", np2_make_bool(vbold->b));
    const NpJsonValue* vitalic = npj_obj_get(item, "italic");
    if (vitalic && vitalic->type == NpJsonValue::J_BOOL) npj_obj_set(out, "italic", np2_make_bool(vitalic->b));
}

EXPORT char* np_style_overrides_normalize(void* raw_doc, void* allowed_doc) {
    NpJsonValue out;
    out.type = NpJsonValue::J_OBJ;
    const NpJsonValue* raw = (const NpJsonValue*)raw_doc;
    const NpJsonValue* allowed_doc_v = (const NpJsonValue*)allowed_doc;
    if (!raw || raw->type != NpJsonValue::J_OBJ || !allowed_doc_v ||
        allowed_doc_v->type != NpJsonValue::J_ARR) {
        return dup_string(npj_dump(out, -1), nullptr);
    }
    std::unordered_set<std::string> allowed;
    for (const auto& item : allowed_doc_v->arr) {
        if (item.type == NpJsonValue::J_STR) allowed.insert(item.str);
    }
    for (const auto& scope : raw->keys) {
        auto it = raw->obj.find(scope);
        if (it == raw->obj.end() || it->second.type != NpJsonValue::J_OBJ) continue;
        const NpJsonValue& raw_modes = it->second;
        NpJsonValue modes;
        modes.type = NpJsonValue::J_OBJ;
        const char* mode_names[] = {"light", "dark"};
        for (const char* mode_name : mode_names) {
            auto mit = raw_modes.obj.find(mode_name);
            if (mit == raw_modes.obj.end() || mit->second.type != NpJsonValue::J_OBJ) continue;
            const NpJsonValue& raw_entries = mit->second;
            NpJsonValue entries;
            entries.type = NpJsonValue::J_OBJ;
            for (const auto& key : raw_entries.keys) {
                if (!allowed.count(key)) continue;
                auto eit = raw_entries.obj.find(key);
                if (eit == raw_entries.obj.end() || eit->second.type != NpJsonValue::J_OBJ) continue;
                NpJsonValue clean_item;
                np2_sanitize_style_item(&eit->second, clean_item);
                if (!clean_item.keys.empty()) npj_obj_set(entries, key, std::move(clean_item));
            }
            if (!entries.keys.empty()) npj_obj_set(modes, mode_name, std::move(entries));
        }
        if (!modes.keys.empty()) npj_obj_set(out, scope, std::move(modes));
    }
    return dup_string(npj_dump(out, -1), nullptr);
}

struct Np2ShortcutParts {
    bool ctrl = false;
    bool alt = false;
    bool shift = false;
    bool win = false;
    std::string key;
    bool ok = false;
};

static bool np2_shortcut_fkey(const std::string& low) {
    if (low.size() < 2 || low.size() > 3 || low[0] != 'f') return false;
    for (size_t i = 1; i < low.size(); i++) if (low[i] < '0' || low[i] > '9') return false;
    return true;
}

static Np2ShortcutParts np2_parse_shortcut(const std::string& raw_in) {
    Np2ShortcutParts out;
    std::string text = npj_trim(raw_in);
    if (text.empty()) return out;
    std::vector<std::string> parts;
    if (text.size() >= 2 && text.compare(text.size() - 2, 2, "++") == 0) {
        std::string body = text.substr(0, text.size() - 2);
        size_t start = 0;
        while (true) {
            size_t pos = body.find('+', start);
            if (pos == std::string::npos) {
                parts.push_back(body.substr(start));
                break;
            }
            parts.push_back(body.substr(start, pos - start));
            start = pos + 1;
        }
        parts.push_back("+");
    } else {
        size_t start = 0;
        while (true) {
            size_t pos = text.find('+', start);
            if (pos == std::string::npos) {
                parts.push_back(text.substr(start));
                break;
            }
            parts.push_back(text.substr(start, pos - start));
            start = pos + 1;
        }
    }
    for (const auto& raw_part : parts) {
        std::string part = npj_trim(raw_part);
        if (part.empty()) continue;
        std::string low = npj_ascii_lower(part);
        bool is_mod = low == "ctrl" || low == "control" || low == "shift" ||
                      low == "alt" || low == "win" || low == "cmd";
        if (is_mod && out.key.empty()) {
            if (low == "ctrl" || low == "control") out.ctrl = true;
            else if (low == "alt") out.alt = true;
            else if (low == "shift") out.shift = true;
            else out.win = true;
        } else {
            out.key = part;
        }
    }
    if (out.key.empty()) return out;
    std::string low = npj_ascii_lower(out.key);
    if (out.key.size() == 1 && ((out.key[0] >= 'a' && out.key[0] <= 'z') ||
                                (out.key[0] >= 'A' && out.key[0] <= 'Z'))) {
        if (out.key[0] >= 'a' && out.key[0] <= 'z') out.key[0] = (char)(out.key[0] - 'a' + 'A');
    } else if (out.key == "+" || low == "plus") out.key = "+";
    else if (out.key == "-" || low == "minus") out.key = "-";
    else if (out.key == "=" || low == "equal") out.key = "=";
    else if (low == "space" || low == "spacebar") out.key = "Space";
    else if (low == "enter" || low == "return") out.key = "Enter";
    else if (low == "esc" || low == "escape") out.key = "Esc";
    else if (low == "del" || low == "delete") out.key = "Del";
    else if (low == "ins" || low == "insert") out.key = "Ins";
    else if (low == "tab") out.key = "Tab";
    else if (low == "backspace") out.key = "Backspace";
    else if (low == "up") out.key = "Up";
    else if (low == "down") out.key = "Down";
    else if (low == "left") out.key = "Left";
    else if (low == "right") out.key = "Right";
    else if (low == "home") out.key = "Home";
    else if (low == "end") out.key = "End";
    else if (low == "pageup" || low == "pgup" || low == "prior") out.key = "PgUp";
    else if (low == "pagedown" || low == "pgdn" || low == "next") out.key = "PgDn";
    else if (np2_shortcut_fkey(low)) {
        std::string letters = low;
        for (char& c : letters) if (c >= 'a' && c <= 'z') c = (char)(c - 'a' + 'A');
        out.key = letters;
    }
    out.ok = true;
    return out;
}

static std::string np2_shortcut_canonical_impl(const Np2ShortcutParts& p) {
    if (!p.ok) return "";
    std::vector<std::string> mods;
    if (p.ctrl) mods.push_back("Ctrl");
    if (p.alt) mods.push_back("Alt");
    if (p.shift) mods.push_back("Shift");
    if (p.win) mods.push_back("Win");
    std::string out;
    for (const auto& m : mods) {
        out += m;
        out += "+";
    }
    out += p.key;
    return out;
}

static bool np2_shortcut_key_valid(const std::string& key) {
    if (key.size() == 1) return true;
    std::string low = npj_ascii_lower(key);
    static const char* keys[] = {
        "space", "enter", "esc", "del", "ins", "tab", "backspace",
        "up", "down", "left", "right", "home", "end", "pgup", "pgdn"
    };
    for (const char* k : keys) if (low == k) return true;
    return np2_shortcut_fkey(low);
}

EXPORT char* np_shortcut_split(const char* raw) {
    Np2ShortcutParts p = np2_parse_shortcut(raw ? raw : "");
    NpJsonValue res;
    res.type = NpJsonValue::J_OBJ;
    NpJsonValue mods;
    mods.type = NpJsonValue::J_ARR;
    if (p.ok) {
        if (p.ctrl) mods.arr.push_back(np2_make_str("ctrl"));
        if (p.alt) mods.arr.push_back(np2_make_str("alt"));
        if (p.shift) mods.arr.push_back(np2_make_str("shift"));
        if (p.win) mods.arr.push_back(np2_make_str("win"));
    }
    npj_obj_set(res, "mods", std::move(mods));
    npj_obj_set(res, "key", np2_make_str(p.ok ? p.key : ""));
    return dup_string(npj_dump(res, -1), nullptr);
}

EXPORT char* np_shortcut_canonical(const char* raw, int* out_len) {
    Np2ShortcutParts p = np2_parse_shortcut(raw ? raw : "");
    return dup_string(np2_shortcut_canonical_impl(p), out_len);
}

EXPORT int np_shortcut_valid(const char* raw) {
    Np2ShortcutParts p = np2_parse_shortcut(raw ? raw : "");
    if (!p.ok) return 0;
    return np2_shortcut_key_valid(p.key) ? 1 : 0;
}

EXPORT char* np_shortcuts_normalize(void* raw_doc, void* valid_ids_doc) {
    NpJsonValue out;
    out.type = NpJsonValue::J_OBJ;
    const NpJsonValue* raw = (const NpJsonValue*)raw_doc;
    const NpJsonValue* valid_doc = (const NpJsonValue*)valid_ids_doc;
    if (!raw || raw->type != NpJsonValue::J_OBJ || !valid_doc || valid_doc->type != NpJsonValue::J_ARR) {
        return dup_string(npj_dump(out, -1), nullptr);
    }
    std::unordered_set<std::string> valid;
    for (const auto& item : valid_doc->arr) {
        if (item.type == NpJsonValue::J_STR) valid.insert(item.str);
    }
    for (const auto& cid : raw->keys) {
        if (!valid.count(cid)) continue;
        auto it = raw->obj.find(cid);
        if (it == raw->obj.end()) continue;
        const NpJsonValue& value = it->second;
        if (value.type == NpJsonValue::J_NULL) continue;
        if (value.type == NpJsonValue::J_ARR || value.type == NpJsonValue::J_OBJ) continue;
        if (value.type == NpJsonValue::J_NUM && (value.is_int ? value.i64 == 0 : value.num == 0.0)) continue;
        std::string text = npj_to_str(&value);
        if (npj_trim(text).empty()) {
            npj_obj_set(out, cid, np2_make_str(""));
            continue;
        }
        Np2ShortcutParts p = np2_parse_shortcut(text);
        if (!p.ok) continue;
        std::string canon = np2_shortcut_canonical_impl(p);
        if (!canon.empty() && np2_shortcut_key_valid(p.key)) npj_obj_set(out, cid, np2_make_str(canon));
    }
    return dup_string(npj_dump(out, -1), nullptr);
}

EXPORT char* np_external_tools_normalize(void* raw_doc) {
    NpJsonValue out;
    out.type = NpJsonValue::J_ARR;
    const NpJsonValue* raw = (const NpJsonValue*)raw_doc;
    if (!raw || raw->type != NpJsonValue::J_ARR) return dup_string("[]", nullptr);
    for (const auto& item : raw->arr) {
        if (item.type != NpJsonValue::J_OBJ) continue;
        const NpJsonValue* vn = npj_obj_get(&item, "name");
        const NpJsonValue* vc = npj_obj_get(&item, "command");
        std::string name = npj_trim((vn && npj_truthy(vn)) ? npj_to_str(vn) : std::string());
        std::string command = npj_trim((vc && npj_truthy(vc)) ? npj_to_str(vc) : std::string());
        if (name.empty() || command.empty()) continue;
        const NpJsonValue* vcwd = npj_obj_get(&item, "cwd");
        std::string cwd = npj_trim((vcwd && npj_truthy(vcwd)) ? npj_to_str(vcwd) : std::string());
        const NpJsonValue* vsave = npj_obj_get(&item, "save_before_run");
        const NpJsonValue* vparse = npj_obj_get(&item, "parse_diagnostics");
        bool save_before_run = vsave ? npj_truthy(vsave) : true;
        bool parse_diagnostics = vparse ? npj_truthy(vparse) : true;
        NpJsonValue clean;
        clean.type = NpJsonValue::J_OBJ;
        npj_obj_set(clean, "name", np2_make_str(name));
        npj_obj_set(clean, "command", np2_make_str(command));
        npj_obj_set(clean, "cwd", np2_make_str(cwd));
        npj_obj_set(clean, "save_before_run", np2_make_bool(save_before_run));
        npj_obj_set(clean, "parse_diagnostics", np2_make_bool(parse_diagnostics));
        out.arr.push_back(std::move(clean));
    }
    return dup_string(npj_dump(out, -1), nullptr);
}

static std::string np2_normcase_path(std::string s) {
    for (char& c : s) {
        if (c == '/') c = '\\';
        else if (c >= 'A' && c <= 'Z') c = (char)(c - 'A' + 'a');
    }
    return s;
}

EXPORT char* np_recent_files_add(void* existing_doc, const char* path, int limit) {
    NpJsonValue out;
    out.type = NpJsonValue::J_ARR;
    if (limit <= 0) limit = 20;
    const NpJsonValue* existing = (const NpJsonValue*)existing_doc;
    std::vector<std::string> items;
    if (existing && existing->type == NpJsonValue::J_ARR) {
        for (const auto& it : existing->arr) {
            if (it.type != NpJsonValue::J_STR) continue;
            items.push_back(it.str);
            if ((int)items.size() >= limit) break;
        }
    }
    std::string target = path ? path : "";
    if (!target.empty()) {
        std::string key = np2_normcase_path(target);
        std::vector<std::string> filtered;
        for (const auto& item : items) {
            if (np2_normcase_path(item) == key) continue;
            filtered.push_back(item);
        }
        items = filtered;
        items.insert(items.begin(), target);
        if ((int)items.size() > limit) items.resize((size_t)limit);
    }
    for (const auto& item : items) out.arr.push_back(np2_make_str(item));
    return dup_string(npj_dump(out, -1), nullptr);
}

static bool np2_reserved_theme_name(const std::wstring& upper) {
    static const wchar_t* names[] = {
        L"CON", L"PRN", L"AUX", L"NUL",
        L"COM1", L"COM2", L"COM3", L"COM4", L"COM5", L"COM6", L"COM7", L"COM8", L"COM9",
        L"LPT1", L"LPT2", L"LPT3", L"LPT4", L"LPT5", L"LPT6", L"LPT7", L"LPT8", L"LPT9"
    };
    for (const wchar_t* n : names) if (upper == n) return true;
    return false;
}

EXPORT char* np_theme_filename(const char* name, int* out_len) {
    std::string raw = (name && *name) ? std::string(name) : std::string("Theme");
    std::wstring w = np_utf8_to_wide(raw);
    auto is_space_w = [](wchar_t c) {
        return c <= L' ' || c == 0x00A0 || c == 0x3000;
    };
    size_t a = 0, b = w.size();
    while (a < b && is_space_w(w[a])) a++;
    while (b > a && is_space_w(w[b - 1])) b--;
    std::wstring base = w.substr(a, b - a);
    if (base.empty()) base = L"Theme";
    std::wstring clean;
    bool prev_bad = false;
    for (wchar_t c : base) {
        bool bad = c < 0x20 || c == L'<' || c == L'>' || c == L':' || c == L'"' ||
                   c == L'/' || c == L'\\' || c == L'|' || c == L'?' || c == L'*';
        if (bad) {
            if (!prev_bad) clean.push_back(L'_');
            prev_bad = true;
        } else {
            clean.push_back(c);
            prev_bad = false;
        }
    }
    auto strip_space_dot = [](std::wstring& s) {
        size_t i = 0, j = s.size();
        while (i < j && (s[i] == L' ' || s[i] == L'.')) i++;
        while (j > i && (s[j - 1] == L' ' || s[j - 1] == L'.')) j--;
        s = s.substr(i, j - i);
    };
    strip_space_dot(clean);
    if (clean.empty()) clean = L"Theme";
    if (clean.size() > 120) {
        clean.resize(120);
        strip_space_dot(clean);
        if (clean.empty()) clean = L"Theme";
    }
    std::wstring upper = clean;
    for (wchar_t& c : upper) if (c >= L'a' && c <= L'z') c = (wchar_t)(c - L'a' + L'A');
    if (np2_reserved_theme_name(upper)) clean = L"_" + clean;
    clean += L".json";
    return dup_string(np_wide_to_utf8(clean), out_len);
}

EXPORT int np_theme_has_content(void* theme_doc) {
    const NpJsonValue* theme = (const NpJsonValue*)theme_doc;
    if (!theme || theme->type != NpJsonValue::J_OBJ) return 0;
    if (npj_truthy(npj_obj_get(theme, "light")) || npj_truthy(npj_obj_get(theme, "dark"))) return 1;
    const NpJsonValue* icon = npj_obj_get(theme, "icon");
    if (!icon || icon->type != NpJsonValue::J_OBJ) return 0;
    const char* keys[] = {"file", "default", "light", "dark"};
    for (const char* key : keys) {
        if (npj_truthy(npj_obj_get(icon, key))) return 1;
    }
    return 0;
}

EXPORT char* np_normalize_forced_lexer(const char* forced, int* out_len) {
    std::string raw = forced ? forced : "";
    std::string low = npj_ascii_lower(raw);
    if (low == "auto" || low == "auto (by file extension)" || low == "text_only") {
        return dup_string("", out_len);
    }
    return dup_string(raw, out_len);
}

EXPORT char* np_text_detect_eol(const char* text, const char* fallback, int* out_len) {
    std::string s = text ? text : "";
    if (s.find("\r\n") != std::string::npos) return dup_string("CRLF", out_len);
    if (s.find('\r') != std::string::npos) return dup_string("CR", out_len);
    if (s.find('\n') != std::string::npos) return dup_string("LF", out_len);
    std::string fb = (fallback && *fallback) ? std::string(fallback) : std::string("LF");
    return dup_string(fb, out_len);
}

EXPORT char* np_text_normalize_newlines(const char* text, int* out_len) {
    std::string para;
    np2_replace_all_newlines(text ? std::string(text) : std::string(), para);
    return dup_string(para, out_len);
}

EXPORT char* np_text_apply_eol(const char* text, const char* eol, int* out_len) {
    std::string normalized;
    np2_replace_all_newlines(text ? std::string(text) : std::string(), normalized);
    if (npj_ascii_lower(npj_trim(eol ? eol : "LF")) != "crlf") return dup_string(normalized, out_len);
    std::string out;
    out.reserve(normalized.size() + normalized.size() / 16 + 16);
    for (char c : normalized) {
        if (c == '\n') out.push_back('\r');
        out.push_back(c);
    }
    return dup_string(out, out_len);
}

EXPORT char* np_decode_process_output(const char* data, int len, int* out_len) {
    if (!data || len <= 0) return dup_string("", out_len);
    std::string raw(data, (size_t)len);
    if (is_valid_utf8(raw)) return dup_string(raw, out_len);
    std::string out;
    int wn = MultiByteToWideChar(CP_ACP, 0, raw.data(), (int)raw.size(), nullptr, 0);
    if (wn > 0) {
        std::wstring w((size_t)wn, L'\0');
        MultiByteToWideChar(CP_ACP, 0, raw.data(), (int)raw.size(), &w[0], wn);
        out = np_wide_to_utf8(w);
        return dup_string(out, out_len);
    }
    wn = MultiByteToWideChar(936, MB_ERR_INVALID_CHARS, raw.data(), (int)raw.size(), nullptr, 0);
    if (wn > 0) {
        std::wstring w((size_t)wn, L'\0');
        MultiByteToWideChar(936, MB_ERR_INVALID_CHARS, raw.data(), (int)raw.size(), &w[0], wn);
        out = np_wide_to_utf8(w);
        return dup_string(out, out_len);
    }
    wn = MultiByteToWideChar(CP_UTF8, 0, raw.data(), (int)raw.size(), nullptr, 0);
    if (wn > 0) {
        std::wstring w((size_t)wn, L'\0');
        MultiByteToWideChar(CP_UTF8, 0, raw.data(), (int)raw.size(), &w[0], wn);
        out = np_wide_to_utf8(w);
        return dup_string(out, out_len);
    }
    return dup_string("", out_len);
}

static void np2_append_symbol_entries(const NpJsonValue* raw,
                                      std::vector<std::pair<std::string, std::string>>& parsed) {
    if (!raw) return;
    if (raw->type == NpJsonValue::J_ARR) {
        for (const auto& entry : raw->arr) {
            if (entry.type != NpJsonValue::J_ARR || entry.arr.size() < 2) continue;
            std::string ch = npj_to_str(&entry.arr[0]);
            std::string name = npj_to_str(&entry.arr[1]);
            if (!ch.empty()) parsed.push_back(std::make_pair(ch, name));
        }
        return;
    }
    if (raw->type != NpJsonValue::J_STR) return;
    std::vector<std::string> lines;
    std::string cur;
    const std::string& s = raw->str;
    for (size_t i = 0; i < s.size(); i++) {
        char c = s[i];
        if (c == '\n' || c == '\r') {
            if (c == '\r' && i + 1 < s.size() && s[i + 1] == '\n') i++;
            lines.push_back(cur);
            cur.clear();
        } else {
            cur.push_back(c);
        }
    }
    if (!cur.empty()) lines.push_back(cur);
    for (const auto& line_raw : lines) {
        std::string line = npj_trim(line_raw);
        if (line.empty()) continue;
        size_t sp = line.find(' ');
        std::string ch = sp == std::string::npos ? line : line.substr(0, sp);
        std::string name = sp == std::string::npos ? ch : npj_trim(line.substr(sp + 1));
        if (name.empty()) name = ch;
        if (!ch.empty()) parsed.push_back(std::make_pair(ch, name));
    }
}

EXPORT char* np_symbol_groups_build(void* source_doc) {
    NpJsonValue result;
    result.type = NpJsonValue::J_ARR;
    const NpJsonValue* source = (const NpJsonValue*)source_doc;
    std::unordered_set<std::string> seen;
    std::vector<std::pair<std::string, std::vector<std::pair<std::string, std::string>>>> groups;
    auto add_group = [&](const std::string& category,
                         const std::vector<std::pair<std::string, std::string>>& raw_items) {
        std::vector<std::pair<std::string, std::string>> items;
        for (const auto& kv : raw_items) {
            if (kv.first.empty() || seen.count(kv.first)) continue;
            seen.insert(kv.first);
            items.push_back(kv);
        }
        if (!items.empty()) groups.push_back(std::make_pair(category, std::move(items)));
    };
    if (source && source->type == NpJsonValue::J_ARR) {
        for (const auto& elem : source->arr) {
            if (elem.type != NpJsonValue::J_ARR || elem.arr.size() < 2) continue;
            std::string category = npj_to_str(&elem.arr[0]);
            std::vector<std::pair<std::string, std::string>> parsed;
            np2_append_symbol_entries(&elem.arr[1], parsed);
            add_group(category, parsed);
        }
    }
    std::vector<std::pair<std::string, std::string>> numbers;
    for (int i = 1; i <= 20; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "circled number %d", i);
        numbers.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x2460 + i - 1)), std::string(buf)));
    }
    for (int i = 1; i <= 20; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "parenthesized number %d", i);
        numbers.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x2474 + i - 1)), std::string(buf)));
    }
    for (int i = 1; i <= 20; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "number %d full stop", i);
        numbers.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x2488 + i - 1)), std::string(buf)));
    }
    for (int i = 1; i <= 10; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "double circled number %d", i);
        numbers.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x24F5 + i - 1)), std::string(buf)));
    }
    for (int i = 1; i <= 10; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "dingbat negative circled number %d", i);
        numbers.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x2776 + i - 1)), std::string(buf)));
    }
    for (int i = 1; i <= 10; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "dingbat circled sans-serif number %d", i);
        numbers.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x2780 + i - 1)), std::string(buf)));
    }
    for (int i = 1; i <= 10; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "dingbat negative circled sans-serif number %d", i);
        numbers.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x278A + i - 1)), std::string(buf)));
    }
    for (int i = 11; i <= 20; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "negative circled number %d", i);
        numbers.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x24EB + i - 11)), std::string(buf)));
    }
    add_group("Enclosed Numbers", numbers);
    std::vector<std::pair<std::string, std::string>> letters;
    for (int i = 0; i < 26; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "circled capital letter %c", (char)('A' + i));
        letters.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x24B6 + i)), std::string(buf)));
    }
    for (int i = 0; i < 26; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "circled small letter %c", (char)('a' + i));
        letters.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x24D0 + i)), std::string(buf)));
    }
    for (int i = 0; i < 26; i++) {
        char buf[64];
        snprintf(buf, sizeof(buf), "parenthesized small letter %c", (char)('a' + i));
        letters.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x249C + i)), std::string(buf)));
    }
    add_group("Enclosed Letters", letters);
    std::vector<std::pair<std::string, std::string>> braille;
    const char* bits[] = {"1", "2", "3", "4", "5", "6"};
    for (int i = 0; i < 64; i++) {
        std::string name;
        if (i == 0) name = "braille blank";
        else {
            name = "braille dots";
            for (int b = 0; b < 6; b++) {
                if (i & (1 << b)) {
                    name += " ";
                    name += bits[b];
                }
            }
        }
        braille.push_back(std::make_pair(np2_utf8_from_cp((uint32_t)(0x2800 + i)), name));
    }
    add_group("Braille Patterns", braille);
    for (const auto& g : groups) {
        NpJsonValue pair;
        pair.type = NpJsonValue::J_ARR;
        pair.arr.push_back(np2_make_str(g.first));
        NpJsonValue list;
        list.type = NpJsonValue::J_ARR;
        for (const auto& item : g.second) {
            NpJsonValue row;
            row.type = NpJsonValue::J_ARR;
            row.arr.push_back(np2_make_str(item.first));
            row.arr.push_back(np2_make_str(item.second));
            list.arr.push_back(std::move(row));
        }
        pair.arr.push_back(std::move(list));
        result.arr.push_back(std::move(pair));
    }
    return dup_string(npj_dump(result, -1), nullptr);
}
