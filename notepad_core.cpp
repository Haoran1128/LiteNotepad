#define NOMINMAX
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
#include <unordered_map>
#include <string_view>

#ifdef _WIN32
#  ifndef _WIN32_WINNT
#    define _WIN32_WINNT 0x0602
#  endif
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
            NpLexerState block_st = st;
            block_st.in_block_comment = 1;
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

EXPORT const char* np_get_language_name(const char* filename, const char* forced_lang) {
    std::string fn = filename ? filename : "";
    std::string fl = forced_lang ? forced_lang : "";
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
    std::string src(text);
    if (src.size() > 8 * 1024 * 1024) return nullptr;

    std::string fn = filename ? filename : "";
    std::string fl = forced_lang ? forced_lang : "";
    NpLangId lang = np_detect_lang(fn, fl);
    if (lang == NP_LANG_TEXT) {
        if (out_end_state) *out_end_state = *start_state;
        return nullptr;
    }

    NpLexerState st = *start_state;
    st.lang_id = (int)lang;
    st.at_line_start = 1;

    std::vector<NpRangeEx> ranges;
    std::vector<NpLexerState> line_states;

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
    NpLangId lang = np_detect_lang(fn, fl);
    if (lang == NP_LANG_TEXT) return nullptr;

    NpLexerState st = np_make_initial_state((int)lang);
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

EXPORT int* np_cpp_highlight(const char* text, int* out_count) {
    return np_syntax_highlight(text, "file.cpp", "cpp", out_count);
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

EXPORT int* np_find_all(const char* text, const char* pattern, int use_regex, int match_case, int* out_count) {
    *out_count = 0;
    if (!text || !pattern || !*pattern) return nullptr;
    std::string src(text), pat(pattern);
    std::vector<std::pair<size_t, size_t>> ms;
    if (use_regex) {
        if (src.size() > 8 * 1024 * 1024) return nullptr;
        std::regex re;
        if (!np_compile_regex(pat, match_case != 0, re)) return nullptr;
        try { np_regex_matches_re(src.data(), src.size(), re, ms); } catch (...) { return nullptr; }
    } else {
        ms = np_literal_matches(src, pat, match_case != 0);
    }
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

template <typename Iter>
static void np_expand_replacement(const std::string& repl, const std::match_results<Iter>& m, std::string& out) {
    for (size_t i = 0; i < repl.size(); i++) {
        char c = repl[i];
        if ((c == '$' || c == '\\') && i + 1 < repl.size()) {
            char nx = repl[i + 1];
            if (nx == '$') { out += '$'; i++; continue; }
            if (c == '$' && nx == '&') { out += m[0].str(); i++; continue; }
            if (nx >= '0' && nx <= '9') {
                size_t gi = (size_t)(nx - '0');
                if (gi < m.size() && m[gi].matched) out.append(m[gi].first, m[gi].second);
                i++; continue;
            }
            if (c == '\\' && (nx == 'n' || nx == 't' || nx == 'r')) {
                out += (nx == 'n') ? '\n' : (nx == 't' ? '\t' : '\r');
                i++; continue;
            }
            if (c == '\\' && nx == '\\') { out += '\\'; i++; continue; }
        }
        out += c;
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

#ifdef _WIN32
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
#endif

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
#ifdef _WIN32
    fs::path root(np_utf8_to_wide(root_str));
#else
    fs::path root(root_str);
#endif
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
                std::string name;
#ifdef _WIN32
                name = np_wide_to_utf8(de.path().filename().wstring());
#else
                name = de.path().filename().string();
#endif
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
                std::string name;
#ifdef _WIN32
                name = np_wide_to_utf8(de.path().filename().wstring());
#else
                name = de.path().filename().string();
#endif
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
        if (!np_read_text_file_utf8(f, content, 5 * 1024 * 1024)) continue;
        scanned++;
        local.clear();
        if (use_regex) {
            try { np_regex_matches_re(content.data(), content.size(), re, local); } catch (...) { continue; }
        } else {
            local = np_literal_matches(content, pattern, match_case != 0);
        }
        if (local.empty()) continue;
        matched_files++;
#ifdef _WIN32
        std::string path_utf8 = np_wide_to_utf8(f.wstring());
#else
        std::string path_utf8 = f.string();
#endif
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

EXPORT char* np_export_html_body(const char* text, const char* filename, const char* forced_lang,
                                 const char* const* tag_colors, int tag_color_count, int* out_len) {
    if (out_len) *out_len = 0;
    if (!text) return nullptr;
    std::string src(text);
    int count4 = 0;
    NpLexerState st = np_make_initial_state(NP_LANG_TEXT);
    NpLexerState end_st{};
    int line_cnt = 0;
    int* r4 = np_syntax_highlight_partial(text, &st, filename, forced_lang, nullptr, 0, &end_st, &line_cnt, &count4);
    int nchars = 0;
    for (size_t i = 0; i < src.size(); i++) if (((unsigned char)src[i] & 0xC0) != 0x80) nchars++;
    std::vector<int> best((size_t)nchars, -1);
    if (r4) {
        int n4 = count4 / 4;
        for (int i = 0; i < n4; i++) {
            int cs = r4[i * 4], ce = r4[i * 4 + 1], tid = r4[i * 4 + 2];
            if (!tag_colors || tid < 0 || tid >= tag_color_count) continue;
            const char* col = tag_colors[tid];
            if (!col || !*col) continue;
            if (cs < 0) cs = 0;
            if (ce > nchars) ce = nchars;
            for (int k = cs; k < ce; k++) if (tid >= best[(size_t)k]) best[(size_t)k] = tid;
        }
        free(r4);
    }
    auto esc = [](const char* p, size_t len, std::string& out) {
        for (size_t i = 0; i < len; i++) {
            char c = p[i];
            if (c == '&') out += "&amp;";
            else if (c == '<') out += "&lt;";
            else if (c == '>') out += "&gt;";
            else if (c == '"') out += "&quot;";
            else if (c == '\'') out += "&#x27;";
            else out += c;
        }
    };
    std::string out;
    out.reserve(src.size() + src.size() / 2 + 64);
    int nbytes = (int)src.size();
    int p = 0, k = 0;
    while (k < nchars) {
        int tid = best[(size_t)k];
        int seg_p = p, kk = k;
        while (kk < nchars) {
            if (best[(size_t)kk] != tid) break;
            int len = (int)utf8_len((unsigned char)src[seg_p]);
            if (seg_p + len > nbytes) len = 1;
            seg_p += len;
            kk++;
        }
        const char* col = (tag_colors && tid >= 0 && tid < tag_color_count) ? tag_colors[tid] : nullptr;
        if (col && *col) {
            out += "<span style=\"color:";
            out += col;
            out += ";";
            if (tid == 21 || tid == 22 || tid == 25) out += "font-weight:bold;";
            else if (tid == 23) out += "font-style:italic;";
            out += "\">";
            esc(src.data() + p, (size_t)(seg_p - p), out);
            out += "</span>";
        } else {
            esc(src.data() + p, (size_t)(seg_p - p), out);
        }
        p = seg_p;
        k = kk;
    }
    if (p < nbytes) esc(src.data() + p, (size_t)(nbytes - p), out);
    return dup_string(out, out_len);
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

EXPORT int* np_find_word(const char* text, const char* word, int* out_count) {
    *out_count = 0;
    if (!text || !word || !*word) return nullptr;
    std::string src(text);
    std::string pattern = "\\b" + regex_escape(word) + "\\b";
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
        int* r = (int*)malloc(sizeof(int)); if (r) *r = 0; return r;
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

EXPORT char* np_get_indent(const char* line_text, int indent_size, int* out_len) {
    *out_len = 0;
    if (!line_text) return nullptr;
    std::string line(line_text), indent;
    size_t i = 0;
    while (i < line.size() && (line[i] == ' ' || line[i] == '\t')) { indent += line[i]; i++; }
    std::string stripped = line.substr(i);
    if (!stripped.empty() && stripped[0] == '}') {
        if (indent.length() >= (size_t)indent_size)
            indent = indent.substr(0, indent.length() - indent_size);
    }
    size_t end = line.find_last_not_of(" \t\r\n");
    if (end != std::string::npos && line[end] == '{')
        indent += std::string(indent_size, ' ');
    return dup_string(indent, out_len);
}

EXPORT void np_free(void* p) { free(p); }
static void np_lcs_len_row(const std::vector<size_t>& a, int as, int ae,
                           const std::vector<size_t>& b, int bs, int be,
                           std::vector<int>& out) {
    int m = be - bs;
    out.assign(m + 1, 0);
    std::vector<int> prev(m + 1, 0);
    for (int i = as; i < ae; i++) {
        prev[0] = 0;
        for (int j = 0; j < m; j++) {
            if (a[i] == b[bs + j]) prev[j + 1] = out[j] + 1;
            else prev[j + 1] = std::max(out[j + 1], prev[j]);
        }
        out.swap(prev);
    }
}

static void np_hirschberg(const std::vector<size_t>& a, int as, int ae,
                          const std::vector<size_t>& b, int bs, int be,
                          std::vector<std::pair<char, int>>& script) {
    if (as >= ae) {
        for (int j = bs; j < be; j++) script.push_back({'+', j});
        return;
    }
    if (bs >= be) {
        for (int i = as; i < ae; i++) script.push_back({'-', i});
        return;
    }
    if (ae - as == 1) {
        bool found = false;
        for (int j = bs; j < be; j++) {
            if (a[as] == b[j]) {
                for (int k = bs; k < j; k++) script.push_back({'+', k});
                script.push_back({' ', as});
                for (int k = j + 1; k < be; k++) script.push_back({'+', k});
                found = true;
                break;
            }
        }
        if (!found) {
            script.push_back({'-', as});
            for (int k = bs; k < be; k++) script.push_back({'+', k});
        }
        return;
    }
    int mid = as + (ae - as) / 2;
    std::vector<int> left, right;
    np_lcs_len_row(a, as, mid, b, bs, be, left);
    std::vector<size_t> ar, br;
    for (int i = ae - 1; i >= mid; i--) ar.push_back(a[i]);
    for (int j = be - 1; j >= bs; j--) br.push_back(b[j]);
    np_lcs_len_row(ar, 0, (int)ar.size(), br, 0, (int)br.size(), right);
    int m = be - bs;
    int best = -1, best_j = 0;
    for (int j = 0; j <= m; j++) {
        int v = left[j] + right[m - j];
        if (v > best) { best = v; best_j = j; }
    }
    np_hirschberg(a, as, mid, b, bs, bs + best_j, script);
    np_hirschberg(a, mid, ae, b, bs + best_j, be, script);
}

EXPORT char* np_diff_text(const char* text1, const char* text2, int* out_len) {
    *out_len = 0;
    if (!text1 || !text2) return nullptr;
    std::vector<std::string> A = split_string_lines(text1);
    std::vector<std::string> B = split_string_lines(text2);
    int N = (int)A.size(), M = (int)B.size();
    if ((int64_t)N * M > 20000000) return nullptr;
    if (N == 0 && M == 0) return dup_string("", out_len);

    std::vector<size_t> ha(N), hb(M);
    std::hash<std::string> hasher;
    for (int i = 0; i < N; i++) ha[i] = hasher(A[i]);
    for (int j = 0; j < M; j++) hb[j] = hasher(B[j]);

    std::vector<std::pair<char, int>> script;
    np_hirschberg(ha, 0, N, hb, 0, M, script);

    std::string out;
    out.reserve(strlen(text1) + strlen(text2) + 1024);
    for (auto& pr : script) {
        out += pr.first;
        out += ' ';
        if (pr.first == '+') out += B[pr.second];
        else out += A[pr.second];
        out += '\n';
    }
    return dup_string(out, out_len);
}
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
    double num = 0;
    std::string str;
    std::vector<NpJsonValue> arr;
    std::unordered_map<std::string, NpJsonValue> obj;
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
        while (i < s.size() && isdigit((unsigned char)s[i])) i++;
        if (i < s.size() && s[i] == '.') { i++; while (i < s.size() && isdigit((unsigned char)s[i])) i++; }
        if (i < s.size() && (s[i]=='e'||s[i]=='E')) {
            i++;
            if (i < s.size() && (s[i]=='+'||s[i]=='-')) i++;
            while (i < s.size() && isdigit((unsigned char)s[i])) i++;
        }
        out.type = NpJsonValue::J_NUM;
        out.num = strtod(s.substr(start, i - start).c_str(), nullptr);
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

static std::vector<NpMacroOp> np_macro_ops_from_json(const std::string& json) {
    std::vector<NpMacroOp> ops;
    NpJsonValue root;
    size_t i = 0;
    if (!np_json_parse_value(json, i, root) || root.type != NpJsonValue::J_OBJ) return ops;
    auto it_ops = root.obj.find("ops");
    if (it_ops == root.obj.end() || it_ops->second.type != NpJsonValue::J_ARR) return ops;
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

EXPORT void np_macro_from_json(void* handle, const char* json) {
    if (!handle || !json) return;
    auto* rec = (NpMacroRecorder*)handle;
    rec->ops = np_macro_ops_from_json(json);
    np_macro_compress_ops(rec->ops);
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

/* =====================================================================
 * Autocomplete (input suggestions) & matching bracket lookup
 * ===================================================================== */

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
        "set_tests_properties","set_target_properties","ctest_test","build_command",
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

    NpLangId lang = np_detect_lang(filename ? filename : "", forced_lang ? forced_lang : "");

    std::unordered_set<std::string> kwset;
    for (auto* setp : np_lang_kw_sets(lang)) {
        for (auto sv : *setp) {
            std::string w(sv);
            if (!np_istarts_with_ci(w, prefix_low)) continue;
            if (w.size() == prefix.size() && np_to_lower(w) == prefix_low) continue;
            kwset.insert(std::move(w));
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
        if (!np_is_ident_start(c)) continue;   /* pure number token */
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
    std::sort(cands.begin(), cands.end(), [](const NpAcCand& a, const NpAcCand& b) {
        if (a.exact != b.exact) return a.exact > b.exact;
        if (a.kw != b.kw) return a.kw > b.kw;
        if (a.freq != b.freq) return a.freq > b.freq;
        if (a.w.size() != b.w.size()) return a.w.size() < b.w.size();
        return a.w < b.w;
    });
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

EXPORT int* np_find_matching_bracket(const char* text, int cursor_pos, int* out_count) {
    if (out_count) *out_count = 0;
    if (!text) return nullptr;
    std::string src(text);
    size_t blen = src.size();
    if (blen == 0) return nullptr;

    size_t bpos = np_char_to_byte(src, cursor_pos);
    auto is_br = [](char ch) {
        return ch == '(' || ch == ')' || ch == '[' || ch == ']' || ch == '{' || ch == '}';
    };
    auto prev_start = [&](size_t b) -> size_t {
        if (b == 0) return 0;
        size_t p = b - 1;
        while (p > 0 && ((unsigned char)src[p] & 0xC0) == 0x80) p--;
        return p;
    };
    size_t target = blen; char ch = 0;
    if (bpos < blen && is_br(src[bpos])) {
        target = bpos; ch = src[bpos];
    } else if (bpos > 0) {
        size_t p = prev_start(bpos);
        if (p < blen && is_br(src[p])) { target = p; ch = src[p]; }
    }
    if (target == blen) return nullptr;

    long long match_byte = -1;
    if (ch == '(' || ch == '[' || ch == '{') {
        char open = ch;
        char close = ch == '(' ? ')' : (ch == '[' ? ']' : '}');
        int depth = 1;
        for (size_t i = target + 1; i < blen; i++) {
            char c = src[i];
            if (c == open) depth++;
            else if (c == close) { depth--; if (depth == 0) { match_byte = (long long)i; break; } }
        }
    } else {
        char close = ch;
        char open = ch == ')' ? '(' : (ch == ']' ? '[' : '{');
        int depth = 1;
        for (size_t i = target; i > 0;) {
            i--;
            char c = src[i];
            if (c == close) depth++;
            else if (c == open) { depth--; if (depth == 0) { match_byte = (long long)i; break; } }
        }
    }
    if (match_byte < 0) return nullptr;

    size_t mb = (size_t)match_byte;
    size_t open_b = (ch == '(' || ch == '[' || ch == '{') ? target : mb;
    size_t close_b = (ch == '(' || ch == '[' || ch == '{') ? mb : target;
    int* res = (int*)malloc(2 * sizeof(int));
    if (!res) return nullptr;
    res[0] = np_byte_to_char(src, open_b);
    res[1] = np_byte_to_char(src, close_b);
    if (out_count) *out_count = 2;
    return res;
}