#include <windows.h>
#include <algorithm>
#include <cctype>
#include <cmath>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <filesystem>
#include <string>
#include <vector>

namespace fs = std::filesystem;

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
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), nullptr, 0);
    UINT cp = CP_UTF8;
    DWORD flags = MB_ERR_INVALID_CHARS;
    if (n <= 0) {
        cp = CP_ACP;
        flags = 0;
        n = MultiByteToWideChar(cp, flags, s.data(), (int)s.size(), nullptr, 0);
        if (n <= 0) return L"";
    }
    std::wstring out((size_t)n, L'\0');
    MultiByteToWideChar(cp, flags, s.data(), (int)s.size(), &out[0], n);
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

static std::string JsonEscape(const std::string& s) {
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

static std::string JsonStringArray(const std::vector<std::string>& items) {
    std::string out = "[";
    for (size_t i = 0; i < items.size(); ++i) {
        if (i) out += ",";
        out += JsonEscape(items[i]);
    }
    out += "]";
    return out;
}

static bool WriteBlobString(std::string& blob, const std::string& s) {
    uint32_t n = (uint32_t)s.size();
    blob.append((const char*)&n, sizeof(n));
    blob.append(s);
    return true;
}

static bool ReadBlobString(const std::string& blob, size_t& pos, std::string& out) {
    if (pos + 4 > blob.size()) return false;
    uint32_t n = 0;
    memcpy(&n, blob.data() + pos, 4);
    pos += 4;
    if (pos + n > blob.size()) return false;
    out.assign(blob.data() + pos, n);
    pos += n;
    return true;
}

static std::vector<std::string> ParseBlob(const char* data, int len) {
    std::vector<std::string> out;
    if (!data || len <= 0) return out;
    std::string blob(data, (size_t)len);
    size_t pos = 0;
    std::string item;
    while (pos < blob.size()) {
        if (!ReadBlobString(blob, pos, item)) break;
        out.push_back(item);
    }
    return out;
}

static std::wstring TrimW(const std::wstring& s) {
    size_t a = 0;
    size_t b = s.size();
    while (a < b && (s[a] == L' ' || s[a] == L'\t' || s[a] == L'\r' || s[a] == L'\n')) ++a;
    while (b > a && (s[b - 1] == L' ' || s[b - 1] == L'\t' || s[b - 1] == L'\r' || s[b - 1] == L'\n')) --b;
    return s.substr(a, b - a);
}

static bool IsAbsW(const std::wstring& p) {
    if (p.empty()) return false;
    if (p[0] == L'\\' || p[0] == L'/') return true;
    if (p.size() >= 3 && iswalpha(p[0]) && p[1] == L':' && (p[2] == L'\\' || p[2] == L'/')) return true;
    return false;
}

static std::wstring FullPathW(const std::wstring& p) {
    if (p.empty()) return L"";
    DWORD need = GetFullPathNameW(p.c_str(), 0, nullptr, nullptr);
    if (need == 0) return p;
    std::wstring buf((size_t)need, L'\0');
    DWORD n = GetFullPathNameW(p.c_str(), need, &buf[0], nullptr);
    if (n == 0 || n >= need) return p;
    buf.resize(n);
    for (auto& ch : buf) {
        if (ch == L'/') ch = L'\\';
    }
    try {
        fs::path np = fs::path(buf).lexically_normal();
        std::wstring norm = np.native();
        while (norm.size() > 3 && (norm.back() == L'\\' || norm.back() == L'/')) norm.pop_back();
        if (!norm.empty()) return norm;
    } catch (...) {
    }
    return buf;
}

static std::wstring LowerW(std::wstring s) {
    for (auto& ch : s) ch = (wchar_t)towlower(ch);
    return s;
}

static std::wstring ResolveExtraW(const std::wstring& raw_item, const std::wstring& base_dir) {
    std::wstring item = TrimW(raw_item);
    while (item.size() >= 2 && item.front() == L'"' && item.back() == L'"') {
        item = TrimW(item.substr(1, item.size() - 2));
    }
    if (item.empty()) return L"";
    if (!item.empty() && item[0] == L'%') {
        DWORD need = ExpandEnvironmentStringsW(item.c_str(), nullptr, 0);
        if (need > 0) {
            std::wstring buf(need, L'\0');
            DWORD got = ExpandEnvironmentStringsW(item.c_str(), &buf[0], need);
            if (got > 0 && got <= need) {
                buf.resize(got > 0 ? got - 1 : 0);
                item = buf;
            }
        }
    }
    if (!item.empty() && item[0] == L'~' && (item.size() == 1 || item[1] == L'\\' || item[1] == L'/')) {
        wchar_t prof[32768];
        DWORD n = GetEnvironmentVariableW(L"USERPROFILE", prof, 32768);
        if (n > 0 && n < 32768) {
            item = std::wstring(prof, n) + item.substr(1);
        }
    }
    std::wstring path = IsAbsW(item) ? item : (base_dir + L"\\" + item);
    std::wstring full = FullPathW(path);
    try {
        fs::path np = fs::path(full).lexically_normal();
        std::wstring norm = np.native();
        while (norm.size() > 3 && (norm.back() == L'\\' || norm.back() == L'/')) norm.pop_back();
        if (!norm.empty()) return norm;
    } catch (...) {
    }
    return full;
}

static std::string NormalizeKey(const std::string& path) {
    if (path.empty()) return "";
    std::wstring full = FullPathW(Utf8ToWide(path));
    return WideToUtf8(LowerW(full));
}

static bool FileExistsW(const std::wstring& path) {
    if (path.empty()) return false;
    DWORD attrs = GetFileAttributesW(path.c_str());
    if (attrs == INVALID_FILE_ATTRIBUTES) return false;
    return (attrs & FILE_ATTRIBUTE_DIRECTORY) == 0;
}

static std::string ResolveExtra(const std::string& item, const std::string& base_dir) {
    std::wstring base = Utf8ToWide(base_dir);
    std::wstring out = ResolveExtraW(Utf8ToWide(item), base);
    return WideToUtf8(out);
}

static std::string MakeRelative(const std::string& path, const std::string& base_dir) {
    std::wstring pw = FullPathW(Utf8ToWide(path));
    std::wstring bw = FullPathW(Utf8ToWide(base_dir));
    fs::path pp(pw);
    fs::path bp(bw);
    auto pit = pp.begin();
    auto bit = bp.begin();
    while (pit != pp.end() && bit != bp.end() && LowerW(pit->native()) == LowerW(bit->native())) {
        ++pit;
        ++bit;
    }
    if (bit != bp.end()) {
        return WideToUtf8(pw);
    }
    fs::path rel;
    for (; pit != pp.end(); ++pit) rel /= *pit;
    if (rel.empty()) return ".";
    return WideToUtf8(rel.native());
}

static bool HasCppExt(const std::string& path) {
    std::string name = path;
    size_t slash = name.find_last_of("/\\");
    if (slash != std::string::npos) name = name.substr(slash + 1);
    size_t dot = name.find_last_of('.');
    if (dot == std::string::npos) return false;
    std::string ext = name.substr(dot);
    for (auto& ch : ext) ch = (char)tolower((unsigned char)ch);
    return ext == ".cpp" || ext == ".h" || ext == ".hpp" || ext == ".c" ||
           ext == ".cc" || ext == ".cxx" || ext == ".hxx";
}

static std::string QuoteArgW(const std::wstring& arg) {
    if (arg.empty()) return "\"\"";
    bool need = false;
    for (wchar_t ch : arg) {
        if (ch == L' ' || ch == L'\t' || ch == L'"') { need = true; break; }
    }
    if (!need) return WideToUtf8(arg);
    std::wstring out;
    out.push_back(L'"');
    size_t backslashes = 0;
    for (wchar_t ch : arg) {
        if (ch == L'\\') {
            ++backslashes;
        } else if (ch == L'"') {
            out.append(backslashes * 2 + 1, L'\\');
            out.push_back(L'"');
            backslashes = 0;
        } else {
            if (backslashes) {
                out.append(backslashes, L'\\');
                backslashes = 0;
            }
            out.push_back(ch);
        }
    }
    out.append(backslashes * 2, L'\\');
    out.push_back(L'"');
    return WideToUtf8(out);
}

static std::string DecodeProcessOutput(const std::string& raw) {
    if (raw.empty()) return "";
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, raw.data(), (int)raw.size(), nullptr, 0);
    UINT cp = CP_UTF8;
    DWORD flags = MB_ERR_INVALID_CHARS;
    if (n <= 0) {
        cp = CP_ACP;
        flags = 0;
        n = MultiByteToWideChar(cp, flags, raw.data(), (int)raw.size(), nullptr, 0);
        if (n <= 0) return raw;
    }
    std::wstring w((size_t)n, L'\0');
    MultiByteToWideChar(cp, flags, raw.data(), (int)raw.size(), &w[0], n);
    return WideToUtf8(w);
}

static std::wstring EnvVarW(const wchar_t* name) {
    DWORD need = GetEnvironmentVariableW(name, nullptr, 0);
    if (need == 0) return L"";
    std::wstring buf((size_t)need, L'\0');
    DWORD got = GetEnvironmentVariableW(name, &buf[0], need);
    if (got == 0 || got >= need) return L"";
    buf.resize(got);
    return buf;
}

static std::string RunCaptureRaw(const std::wstring& cmdline) {
    std::vector<wchar_t> buf(cmdline.begin(), cmdline.end());
    buf.push_back(L'\0');
    SECURITY_ATTRIBUTES sa{};
    sa.nLength = sizeof(sa);
    sa.bInheritHandle = TRUE;
    HANDLE hRead = nullptr;
    HANDLE hWrite = nullptr;
    if (!CreatePipe(&hRead, &hWrite, &sa, 0)) return "";
    SetHandleInformation(hRead, HANDLE_FLAG_INHERIT, 0);
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    si.hStdOutput = hWrite;
    si.hStdError = hWrite;
    si.hStdInput = nullptr;
    PROCESS_INFORMATION pi{};
    BOOL ok = CreateProcessW(nullptr, buf.data(), nullptr, nullptr, TRUE,
                             CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi);
    CloseHandle(hWrite);
    if (!ok) {
        CloseHandle(hRead);
        return "";
    }
    std::string raw;
    char tmp[4096];
    DWORD got = 0;
    while (ReadFile(hRead, tmp, sizeof(tmp), &got, nullptr) && got > 0) raw.append(tmp, got);
    CloseHandle(hRead);
    WaitForSingleObject(pi.hProcess, INFINITE);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return DecodeProcessOutput(raw);
}

static std::string TrimStd(const std::string& s) {
    size_t a = 0;
    size_t b = s.size();
    while (a < b && (s[a] == ' ' || s[a] == '\t' || s[a] == '\r' || s[a] == '\n')) ++a;
    while (b > a && (s[b - 1] == ' ' || s[b - 1] == '\t' || s[b - 1] == '\r' || s[b - 1] == '\n')) --b;
    return s.substr(a, b - a);
}

static std::string DetectMsvcEnv() {
    std::vector<std::wstring> roots;
    const wchar_t* names[] = {L"ProgramFiles(x86)", L"ProgramFiles"};
    for (const wchar_t* name : names) {
        std::wstring value = EnvVarW(name);
        if (!value.empty()) roots.push_back(value);
    }
    for (const std::wstring& root : roots) {
        std::wstring vswhere = root + L"\\Microsoft Visual Studio\\Installer\\vswhere.exe";
        if (!FileExistsW(vswhere)) continue;
        std::wstring cmdline = Utf8ToWide(QuoteArgW(vswhere)) +
            L" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath";
        std::string output = RunCaptureRaw(cmdline);
        size_t start = 0;
        while (start <= output.size()) {
            size_t end = output.find_first_of("\r\n", start);
            if (end == std::string::npos) end = output.size();
            std::string line = TrimStd(output.substr(start, end - start));
            if (!line.empty()) {
                std::wstring candidate = Utf8ToWide(line) + L"\\VC\\Auxiliary\\Build\\vcvars64.bat";
                if (FileExistsW(candidate)) return WideToUtf8(FullPathW(candidate));
            }
            if (end >= output.size()) break;
            start = end + 1;
        }
    }
    std::vector<std::wstring> candidates;
    for (const std::wstring& root : roots) {
        fs::path base = fs::path(root) / L"Microsoft Visual Studio";
        std::error_code ec;
        if (!fs::is_directory(base, ec)) continue;
        for (fs::directory_iterator it(base, ec), end; !ec && it != end; it.increment(ec)) {
            std::error_code ec2;
            if (!it->is_directory(ec2)) continue;
            for (fs::directory_iterator jt(it->path(), ec2), end2; !ec2 && jt != end2; jt.increment(ec2)) {
                std::error_code ec3;
                if (!jt->is_directory(ec3)) continue;
                fs::path bat = jt->path() / L"VC" / L"Auxiliary" / L"Build" / L"vcvars64.bat";
                if (FileExistsW(bat.native())) candidates.push_back(bat.native());
            }
        }
    }
    if (candidates.empty()) return "";
    std::sort(candidates.begin(), candidates.end(), [](const std::wstring& a, const std::wstring& b) {
        return LowerW(a) > LowerW(b);
    });
    return WideToUtf8(FullPathW(candidates.front()));
}

static std::string QuoteCmdArgW(const std::wstring& arg) {
    if (arg.empty()) return "\"\"";
    bool need = false;
    for (wchar_t ch : arg) {
        if (ch == L' ' || ch == L'\t' || ch == L'"' || ch == L'&' || ch == L'|' ||
            ch == L'<' || ch == L'>' || ch == L'(' || ch == L')' || ch == L'^' ||
            ch == L'%' || ch == L'!' || ch == L';' || ch == L',') {
            need = true;
            break;
        }
    }
    if (!need) return WideToUtf8(arg);
    return QuoteArgW(arg);
}

static bool ParseMsvcTail(const std::string& line, size_t start, std::string& tag, std::string& message) {
    size_t n = line.size();
    size_t p = start;
    while (p < n && (line[p] == ' ' || line[p] == '\t')) ++p;
    if (line.compare(p, 13, "Command line ") == 0) p += 13;
    std::string level;
    size_t llen = 0;
    if (line.compare(p, 11, "fatal error") == 0) { level = "fatal error"; llen = 11; }
    else if (line.compare(p, 5, "error") == 0) { level = "error"; llen = 5; }
    else if (line.compare(p, 7, "warning") == 0) { level = "warning"; llen = 7; }
    else if (line.compare(p, 4, "note") == 0) { level = "note"; llen = 4; }
    else return false;
    if (p + llen < n) {
        unsigned char next = (unsigned char)line[p + llen];
        if (isalnum(next) || next == '_') return false;
    }
    p += llen;
    while (p < n && (line[p] == ' ' || line[p] == '\t')) ++p;
    std::string code;
    if (p < n && line[p] >= 'A' && line[p] <= 'Z') {
        size_t cp = p;
        while (cp < n && isalnum((unsigned char)line[cp])) ++cp;
        if (cp > p + 1) {
            code = line.substr(p, cp - p);
            p = cp;
            while (p < n && (line[p] == ' ' || line[p] == '\t')) ++p;
        }
    }
    if (p < n && line[p] == ':') {
        ++p;
        while (p < n && (line[p] == ' ' || line[p] == '\t')) ++p;
    } else if (!code.empty()) {
        return false;
    }
    message = line.substr(p);
    if (level == "fatal error" || level == "error") tag = "diag_error";
    else if (level == "warning") tag = "diag_warning";
    else tag = "diag_note";
    std::string prefix = tag == "diag_error" ? "[Error] " : (tag == "diag_warning" ? "[Warning] " : "[Note] ");
    if (!code.empty()) message = prefix + code + ": " + message;
    else message = prefix + message;
    return true;
}

static bool ParsePositiveInt(const std::string& s, long long& value) {
    if (s.empty()) return false;
    long long v = 0;
    for (char ch : s) {
        if (ch < '0' || ch > '9') return false;
        v = v * 10 + (ch - '0');
        if (v > 1000000000LL) return false;
    }
    value = v;
    return true;
}

struct MsvcRow {
    std::string line;
    std::string col;
    std::string file;
    std::string message;
    std::string tag;
    std::string abs_path;
    int src_line = 0;
    int src_col = 0;
};

static bool ParseMsvcLocatedRow(const std::string& line, const std::string& base_dir, MsvcRow& row) {
    size_t n = line.size();
    for (size_t rp = 0; rp < n; ++rp) {
        if (line[rp] != ')') continue;
        size_t e = rp;
        while (e > 0 && (line[e - 1] == ' ' || line[e - 1] == '\t')) --e;
        size_t num2_end = e;
        while (e > 0 && isdigit((unsigned char)line[e - 1])) --e;
        if (e == num2_end) continue;
        std::string tok2 = line.substr(e, num2_end - e);
        size_t before = e;
        while (before > 0 && (line[before - 1] == ' ' || line[before - 1] == '\t')) --before;
        bool has_col = false;
        std::string tok1;
        if (before > 0 && line[before - 1] == ',') {
            has_col = true;
            size_t b = before - 1;
            while (b > 0 && (line[b - 1] == ' ' || line[b - 1] == '\t')) --b;
            size_t d1_end = b;
            while (b > 0 && isdigit((unsigned char)line[b - 1])) --b;
            if (b == d1_end) continue;
            tok1 = line.substr(b, d1_end - b);
            before = b;
        } else {
            tok1 = tok2;
            tok2 = "1";
        }
        size_t lp = before;
        while (lp > 0 && (line[lp - 1] == ' ' || line[lp - 1] == '\t')) --lp;
        if (lp == 0 || line[lp - 1] != '(') continue;
        size_t open = lp - 1;
        std::string file = TrimStd(line.substr(0, open));
        while (file.size() >= 2 && file.front() == '"' && file.back() == '"') {
            file = TrimStd(file.substr(1, file.size() - 2));
        }
        if (file.empty()) continue;
        size_t after = rp + 1;
        while (after < n && (line[after] == ' ' || line[after] == '\t')) ++after;
        if (after >= n || line[after] != ':') continue;
        std::string tag;
        std::string message;
        if (!ParseMsvcTail(line, after + 1, tag, message)) continue;
        long long line_no = 0;
        long long col_no = 0;
        if (!ParsePositiveInt(tok1, line_no) || !ParsePositiveInt(tok2, col_no)) continue;
        std::wstring pathw = Utf8ToWide(file);
        std::wstring basew = Utf8ToWide(base_dir);
        std::wstring full = IsAbsW(pathw) ? FullPathW(pathw) : FullPathW(basew.empty() ? pathw : basew + L"\\" + pathw);
        std::string abs_path = WideToUtf8(full);
        row.line = std::to_string(line_no);
        row.col = has_col ? std::to_string(col_no) : "";
        row.file = MakeRelative(abs_path, base_dir);
        row.message = message;
        row.tag = tag;
        row.abs_path = abs_path;
        row.src_line = (int)(line_no < 1 ? 1 : line_no);
        row.src_col = (int)(has_col && col_no >= 1 ? col_no : 1);
        return true;
    }
    return false;
}

static bool ParseMsvcSimpleRow(const std::string& line, const std::string& base_dir, MsvcRow& row) {
    size_t pos = 0;
    while (true) {
        size_t colon = line.find(':', pos);
        if (colon == std::string::npos) return false;
        std::string tag;
        std::string message;
        if (ParseMsvcTail(line, colon + 1, tag, message)) {
            std::string prefix = TrimStd(line.substr(0, colon));
            std::string lower = prefix;
            for (char& ch : lower) ch = (char)tolower((unsigned char)ch);
            bool looks_file = !prefix.empty() &&
                (prefix.find('.') != std::string::npos || prefix.find('\\') != std::string::npos ||
                 prefix.find('/') != std::string::npos || lower == "cl" || lower == "link");
            if (!looks_file) return false;
            if (lower == "cl" || lower == "link") {
                row.file = prefix;
                row.abs_path = "";
            } else {
                std::wstring pathw = Utf8ToWide(prefix);
                std::wstring basew = Utf8ToWide(base_dir);
                std::wstring full = IsAbsW(pathw) ? FullPathW(pathw) : FullPathW(basew.empty() ? pathw : basew + L"\\" + pathw);
                std::string abs_path = WideToUtf8(full);
                row.file = MakeRelative(abs_path, base_dir);
                row.abs_path = "";
            }
            row.line = "";
            row.col = "";
            row.message = message;
            row.tag = tag;
            row.src_line = 0;
            row.src_col = 0;
            return true;
        }
        pos = colon + 1;
    }
}

static std::string MsvcRowsJson(const std::string& text, const std::string& base_dir) {
    std::vector<MsvcRow> rows;
    size_t start = 0;
    size_t i = 0;
    size_t n = text.size();
    while (i <= n) {
        if (i == n || text[i] == '\n' || text[i] == '\r') {
            std::string line = TrimStd(text.substr(start, i - start));
            if (!line.empty()) {
                MsvcRow row;
                if (ParseMsvcLocatedRow(line, base_dir, row) || ParseMsvcSimpleRow(line, base_dir, row)) {
                    rows.push_back(row);
                }
            }
            if (i < n && text[i] == '\r' && i + 1 < n && text[i + 1] == '\n') ++i;
            start = i + 1;
        }
        ++i;
    }
    std::string json = "[";
    for (size_t idx = 0; idx < rows.size(); ++idx) {
        if (idx) json += ",";
        const MsvcRow& r = rows[idx];
        json += "{\"line\":" + JsonEscape(r.line) +
                ",\"col\":" + JsonEscape(r.col) +
                ",\"file\":" + JsonEscape(r.file) +
                ",\"message\":" + JsonEscape(r.message) +
                ",\"tag\":" + JsonEscape(r.tag) +
                ",\"abs_path\":" + JsonEscape(r.abs_path) +
                ",\"src_line\":" + std::to_string(r.src_line) +
                ",\"src_col\":" + std::to_string(r.src_col) + "}";
    }
    json += "]";
    return json;
}

static std::string RunCommandJson(const std::vector<std::string>& cmd, const std::string& cwd) {
    if (cmd.empty()) return "{\"ok\":false,\"error\":\"command_failed\",\"message\":\"Empty command.\"}";
    std::wstring cmdline;
    bool raw_shell = cmd.size() == 5 && LowerW(Utf8ToWide(cmd[0])) == L"cmd.exe" &&
                     cmd[1] == "/d" && cmd[2] == "/s" && cmd[3] == "/c";
    if (raw_shell) {
        cmdline = L"cmd.exe /d /s /c \"" + Utf8ToWide(cmd[4]) + L"\"";
    } else {
        for (size_t i = 0; i < cmd.size(); ++i) {
            if (i) cmdline.push_back(L' ');
            cmdline += Utf8ToWide(QuoteArgW(Utf8ToWide(cmd[i])));
        }
    }
    std::vector<wchar_t> cmd_buf(cmdline.begin(), cmdline.end());
    cmd_buf.push_back(L'\0');
    std::wstring cwdw = Utf8ToWide(cwd);
    SECURITY_ATTRIBUTES sa{};
    sa.nLength = sizeof(sa);
    sa.bInheritHandle = TRUE;
    HANDLE hRead = nullptr;
    HANDLE hWrite = nullptr;
    if (!CreatePipe(&hRead, &hWrite, &sa, 0)) {
        return "{\"ok\":false,\"error\":\"command_failed\",\"message\":\"Failed to create output pipe.\"}";
    }
    SetHandleInformation(hRead, HANDLE_FLAG_INHERIT, 0);
    HANDLE hNul = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa,
                              OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    si.hStdOutput = hWrite;
    si.hStdError = hWrite;
    si.hStdInput = (hNul != INVALID_HANDLE_VALUE) ? hNul : nullptr;
    PROCESS_INFORMATION pi{};
    BOOL ok = CreateProcessW(nullptr, cmd_buf.data(), nullptr, nullptr, TRUE,
                             CREATE_NO_WINDOW, nullptr, cwdw.empty() ? nullptr : cwdw.c_str(),
                             &si, &pi);
    DWORD err = GetLastError();
    CloseHandle(hWrite);
    if (hNul != INVALID_HANDLE_VALUE) CloseHandle(hNul);
    if (!ok) {
        CloseHandle(hRead);
        if (err == ERROR_FILE_NOT_FOUND) return "{\"ok\":false,\"error\":\"not_found\"}";
        char msg[128];
        snprintf(msg, sizeof(msg), "Failed to start process (error %lu).", (unsigned long)err);
        return std::string("{\"ok\":false,\"error\":\"command_failed\",\"message\":") + JsonEscape(msg) + "}";
    }
    std::string raw;
    char buffer[8192];
    DWORD got = 0;
    while (ReadFile(hRead, buffer, sizeof(buffer), &got, nullptr) && got > 0) {
        raw.append(buffer, got);
    }
    CloseHandle(hRead);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 0;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    std::string output = DecodeProcessOutput(raw);
    std::string json = "{\"ok\":true,\"code\":" + std::to_string((int)code) +
                       ",\"output\":" + JsonEscape(output) + "}";
    return json;
}

extern "C" {

__declspec(dllexport) void np_cpp_free(void* p) {
    if (p) free(p);
}

__declspec(dllexport) int np_cpp_is_file(const char* path) {
    if (!path) return 0;
    return HasCppExt(std::string(path)) ? 1 : 0;
}

__declspec(dllexport) char* np_cpp_normalize_key(const char* path, int* out_len) {
    std::string key = NormalizeKey(path ? std::string(path) : std::string());
    return AllocCopy(key, out_len);
}

__declspec(dllexport) char* np_cpp_resolve_extra(const char* item, const char* base_dir, int* out_len) {
    std::string out = ResolveExtra(item ? std::string(item) : std::string(),
                                   base_dir ? std::string(base_dir) : std::string());
    return AllocCopy(out, out_len);
}

__declspec(dllexport) char* np_cpp_make_relative(const char* path, const char* base_dir, int* out_len) {
    std::string out = MakeRelative(path ? std::string(path) : std::string(),
                                   base_dir ? std::string(base_dir) : std::string());
    return AllocCopy(out, out_len);
}

__declspec(dllexport) char* np_cpp_resolve_sources(const char* src, const char* extras_blob,
                                                   int extras_len, int* out_len) {
    std::wstring srcw = FullPathW(Utf8ToWide(src ? std::string(src) : std::string()));
    std::string src_s = WideToUtf8(srcw);
    std::wstring basew = fs::path(srcw).parent_path().native();
    std::string base_s = WideToUtf8(basew);
    std::vector<std::string> sources;
    std::vector<std::string> missing;
    std::vector<std::string> seen;
    sources.push_back(src_s);
    seen.push_back(NormalizeKey(src_s));
    for (const std::string& raw : ParseBlob(extras_blob, extras_len)) {
        std::wstring itemw = TrimW(Utf8ToWide(raw));
        if (itemw.empty()) continue;
        std::string item = WideToUtf8(itemw);
        std::wstring pathw = ResolveExtraW(itemw, basew);
        if (pathw.empty()) continue;
        if (!FileExistsW(pathw)) {
            missing.push_back(item);
            continue;
        }
        std::string path = WideToUtf8(pathw);
        std::string key = NormalizeKey(path);
        bool dup = false;
        for (const std::string& k : seen) {
            if (k == key) { dup = true; break; }
        }
        if (dup) continue;
        seen.push_back(key);
        sources.push_back(path);
    }
    std::string json = "{\"sources\":" + JsonStringArray(sources) +
                       ",\"missing\":" + JsonStringArray(missing) + "}";
    return AllocCopy(json, out_len);
}

__declspec(dllexport) char* np_cpp_build_command(const char* gpp, const char* out_exe,
                                                 const char* sources_blob, int sources_len,
                                                 const char* args_blob, int args_len,
                                                 int* out_len) {
    std::vector<std::string> cmd;
    cmd.push_back(gpp ? std::string(gpp) : std::string());
    for (const std::string& s : ParseBlob(sources_blob, sources_len)) cmd.push_back(s);
    cmd.push_back("-o");
    cmd.push_back(out_exe ? std::string(out_exe) : std::string());
    cmd.push_back("-static");
    cmd.push_back("-static-libgcc");
    cmd.push_back("-static-libstdc++");
    cmd.push_back("-fdiagnostics-color=never");
    for (const std::string& a : ParseBlob(args_blob, args_len)) cmd.push_back(a);
    std::string json = JsonStringArray(cmd);
    return AllocCopy(json, out_len);
}

__declspec(dllexport) char* np_cpp_detect_msvc(int* out_len) {
    std::string out = DetectMsvcEnv();
    return AllocCopy(out, out_len);
}

__declspec(dllexport) char* np_cpp_build_msvc_command(const char* vcvars, const char* out_exe,
                                                      const char* sources_blob, int sources_len,
                                                      const char* args_blob, int args_len,
                                                      int* out_len) {
    std::string script = vcvars ? std::string(vcvars) : std::string();
    std::string out = out_exe ? std::string(out_exe) : std::string();
    std::string raw = "call \"" + script + "\" >nul && chcp 65001 >nul && cl /nologo /utf-8 /EHsc /diagnostics:column";
    for (const std::string& a : ParseBlob(args_blob, args_len)) {
        raw += " " + QuoteCmdArgW(Utf8ToWide(a));
    }
    raw += " /Fe:\"" + out + "\"";
    for (const std::string& s : ParseBlob(sources_blob, sources_len)) {
        raw += " " + QuoteCmdArgW(Utf8ToWide(s));
    }
    std::vector<std::string> cmd = {"cmd.exe", "/d", "/s", "/c", raw};
    return AllocCopy(JsonStringArray(cmd), out_len);
}

__declspec(dllexport) char* np_cpp_build_msvc_check_command(const char* vcvars, const char* source,
                                                            const char* args_blob, int args_len,
                                                            int* out_len) {
    std::string script = vcvars ? std::string(vcvars) : std::string();
    std::string src = source ? std::string(source) : std::string();
    std::string raw = "call \"" + script + "\" >nul && chcp 65001 >nul && cl /nologo /utf-8 /EHsc /diagnostics:column /Zs";
    for (const std::string& a : ParseBlob(args_blob, args_len)) {
        raw += " " + QuoteCmdArgW(Utf8ToWide(a));
    }
    raw += " " + QuoteCmdArgW(Utf8ToWide(src));
    std::vector<std::string> cmd = {"cmd.exe", "/d", "/s", "/c", raw};
    return AllocCopy(JsonStringArray(cmd), out_len);
}

__declspec(dllexport) char* np_cpp_parse_msvc_diagnostics(const char* text, const char* base_dir, int* out_len) {
    std::string raw = text ? std::string(text) : std::string();
    std::string base = base_dir ? std::string(base_dir) : std::string();
    return AllocCopy(MsvcRowsJson(raw, base), out_len);
}

__declspec(dllexport) char* np_cpp_run_command(const char* cmd_blob, int cmd_len,
                                               const char* cwd, int* out_len) {
    std::vector<std::string> cmd = ParseBlob(cmd_blob, cmd_len);
    std::string json = RunCommandJson(cmd, cwd ? std::string(cwd) : std::string());
    return AllocCopy(json, out_len);
}

__declspec(dllexport) double np_cpp_coerce_timeout(const char* text, int* ok) {
    if (ok) *ok = 0;
    if (!text) { if (ok) *ok = 1; return 0.0; }
    const char* p = text;
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') ++p;
    const char* end = p + strlen(p);
    while (end > p && (end[-1] == ' ' || end[-1] == '\t' || end[-1] == '\r' || end[-1] == '\n')) --end;
    if (p == end) { if (ok) *ok = 1; return 0.0; }
    std::string buf(p, end);
    char* tail = nullptr;
    errno = 0;
    double val = strtod(buf.c_str(), &tail);
    if (errno != 0 || tail == buf.c_str()) return 0.0;
    while (*tail == ' ' || *tail == '\t' || *tail == '\r' || *tail == '\n') ++tail;
    if (*tail != '\0') return 0.0;
    if (!std::isfinite(val) || val < 0.0 || val > 3600.0) return 0.0;
    if (ok) *ok = 1;
    return val;
}

__declspec(dllexport) char* np_cpp_format_timeout(double value, int* out_len) {
    if (!std::isfinite(value) || value < 0.0) value = 0.0;
    double rounded = std::round(value);
    char buf[64];
    if (std::fabs(value - rounded) < 1e-9) {
        snprintf(buf, sizeof(buf), "%d", (int)rounded);
    } else {
        snprintf(buf, sizeof(buf), "%.6g", value);
    }
    return AllocCopy(std::string(buf), out_len);
}

__declspec(dllexport) int np_cpp_result_mode(int ret_code, int row_count) {
    if (ret_code == 0) return 1;
    if (row_count > 0) return 0;
    return 2;
}

__declspec(dllexport) char* np_cpp_fallback_text(int ret_code, const char* full_output, int* out_len) {
    std::string out = full_output ? std::string(full_output) : std::string();
    if (out.empty()) out = "Compile failed (exit code " + std::to_string(ret_code) + ")";
    return AllocCopy(out, out_len);
}

}
