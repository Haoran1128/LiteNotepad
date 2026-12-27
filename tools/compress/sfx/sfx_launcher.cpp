#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <string>
#include <vector>
#include <filesystem>
#include <system_error>
#include <algorithm>

extern "C" {
#include "7z.h"
#include "7zAlloc.h"
#include "7zBuf.h"
#include "7zCrc.h"
#include "7zTypes.h"
}

namespace fs = std::filesystem;
static const ISzAlloc g_Alloc = { SzAlloc, SzFree };

struct CMemInStream {
    ISeekInStream vt;
    const Byte* data;
    size_t size;
    size_t pos;
};

static SRes MemStream_Read(ISeekInStreamPtr p, void* buf, size_t* size) {
    CMemInStream* s = (CMemInStream*)p;
    size_t want = *size;
    if (s->pos >= s->size) {
        *size = 0;
        return SZ_OK;
    }
    size_t avail = s->size - s->pos;
    if (want > avail) want = avail;
    if (want) {
        memcpy(buf, s->data + s->pos, want);
        s->pos += want;
    }
    *size = want;
    return SZ_OK;
}

static SRes MemStream_Seek(ISeekInStreamPtr p, Int64* pos, ESzSeek origin) {
    CMemInStream* s = (CMemInStream*)p;
    Int64 base = 0;
    if (origin == SZ_SEEK_CUR) base = (Int64)s->pos;
    else if (origin == SZ_SEEK_END) base = (Int64)s->size;
    Int64 np = base + *pos;
    if (np < 0) np = 0;
    if (np > (Int64)s->size) np = (Int64)s->size;
    s->pos = (size_t)np;
    *pos = np;
    return SZ_OK;
}

static bool EnsureDirectory(const std::wstring& path) {
    if (path.empty()) return false;
    std::wstring cur;
    size_t i = 0;
    if (path.size() >= 3 && path[1] == L':' && (path[2] == L'\\' || path[2] == L'/')) {
        cur = path.substr(0, 3);
        i = 3;
    } else if (path.size() >= 2 && path[0] == L'\\' && path[1] == L'\\') {
        i = 2;
    }
    while (i <= path.size()) {
        size_t next = path.find_first_of(L"\\/", i);
        size_t end = (next == std::wstring::npos) ? path.size() : next;
        if (end > i) {
            cur.append(path, i, end - i);
            if (!cur.empty() && cur.back() != L':') {
                if (!CreateDirectoryW(cur.c_str(), NULL)) {
                    DWORD e = GetLastError();
                    if (e != ERROR_ALREADY_EXISTS && !(cur.size() == 3 && cur[1] == L':')) return false;
                }
            }
            if (end < path.size()) cur.push_back(L'\\');
        }
        if (next == std::wstring::npos) break;
        i = next + 1;
    }
    return true;
}

static std::wstring NormalizeArchivePath(const std::wstring& raw) {
    std::wstring s = raw;
    for (auto& c : s) if (c == L'/') c = L'\\';
    while (!s.empty() && (s.front() == L'\\' || s.front() == L'/')) s.erase(s.begin());
    if (s.find(L':') != std::wstring::npos) return L"";
    size_t start = 0;
    while (start <= s.size()) {
        size_t pos = s.find(L'\\', start);
        std::wstring part = s.substr(start, pos == std::wstring::npos ? std::wstring::npos : pos - start);
        if (part == L"..") return L"";
        if (pos == std::wstring::npos) break;
        start = pos + 1;
    }
    return s;
}

static bool ExtractArchive(const Byte* data, size_t dataSize, const std::wstring& outDir, std::wstring& err) {
    CMemInStream ms;
    ms.vt.Read = MemStream_Read;
    ms.vt.Seek = MemStream_Seek;
    ms.data = data;
    ms.size = dataSize;
    ms.pos = 0;

    CLookToRead2 look;
    memset(&look, 0, sizeof(look));
    LookToRead2_CreateVTable(&look, False);
    look.buf = (Byte*)ISzAlloc_Alloc(&g_Alloc, 1 << 18);
    if (!look.buf) {
        err = L"Out of memory";
        return false;
    }
    look.bufSize = 1 << 18;
    look.realStream = &ms.vt;
    LookToRead2_INIT(&look);

    CrcGenerateTable();
    CSzArEx db;
    SzArEx_Init(&db);
    SRes res = SzArEx_Open(&db, &look.vt, &g_Alloc, &g_Alloc);
    if (res != SZ_OK) {
        SzArEx_Free(&db, &g_Alloc);
        ISzAlloc_Free(&g_Alloc, look.buf);
        err = L"Archive open failed";
        return false;
    }

    UInt32 blockIndex = 0xFFFFFFFF;
    Byte* outBuffer = NULL;
    size_t outBufferSize = 0;
    bool ok = true;

    for (UInt32 i = 0; i < db.NumFiles && ok; i++) {
        size_t len = SzArEx_GetFileNameUtf16(&db, i, NULL);
        if (len == 0) continue;
        std::vector<wchar_t> nameBuf(len + 1, 0);
        SzArEx_GetFileNameUtf16(&db, i, (UInt16*)nameBuf.data());
        std::wstring rel = NormalizeArchivePath(std::wstring(nameBuf.data()));
        if (rel.empty()) {
            err = L"Invalid archive entry";
            ok = false;
            break;
        }
        std::wstring full = outDir + L"\\" + rel;
        bool isDir = SzArEx_IsDir(&db, i) != 0;
        if (isDir) {
            if (!EnsureDirectory(full)) {
                err = L"Failed to create directory";
                ok = false;
            }
            continue;
        }
        size_t slash = full.find_last_of(L"\\/");
        if (slash != std::wstring::npos) {
            if (!EnsureDirectory(full.substr(0, slash))) {
                err = L"Failed to create directory";
                ok = false;
                break;
            }
        }
        size_t offset = 0;
        size_t outSizeProcessed = 0;
        res = SzArEx_Extract(&db, &look.vt, i, &blockIndex, &outBuffer, &outBufferSize,
                             &offset, &outSizeProcessed, &g_Alloc, &g_Alloc);
        if (res != SZ_OK) {
            err = L"Archive extract failed";
            ok = false;
            break;
        }
        HANDLE h = CreateFileW(full.c_str(), GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (h == INVALID_HANDLE_VALUE) {
            err = L"Failed to create file";
            ok = false;
            break;
        }
        const Byte* p = outBuffer + offset;
        size_t remain = outSizeProcessed;
        while (remain > 0) {
            DWORD chunk = (DWORD)(remain > (1u << 24) ? (1u << 24) : remain);
            DWORD written = 0;
            if (!WriteFile(h, p, chunk, &written, NULL) || written != chunk) {
                CloseHandle(h);
                err = L"Failed to write file";
                ok = false;
                break;
            }
            p += chunk;
            remain -= chunk;
        }
        CloseHandle(h);
    }

    if (outBuffer) ISzAlloc_Free(&g_Alloc, outBuffer);
    SzArEx_Free(&db, &g_Alloc);
    ISzAlloc_Free(&g_Alloc, look.buf);
    return ok;
}

static bool CopyTree(const fs::path& src, const fs::path& dst) {
    std::error_code ec;
    if (!fs::exists(src, ec) || !fs::is_directory(src, ec)) return true;
    fs::create_directories(dst, ec);
    ec.clear();
    fs::recursive_directory_iterator it(src, fs::directory_options::skip_permission_denied, ec), end;
    for (; !ec && it != end; it.increment(ec)) {
        const fs::directory_entry& e = *it;
        std::error_code relEc;
        fs::path rel = fs::relative(e.path(), src, relEc);
        if (relEc || rel.empty()) continue;
        fs::path target = dst / rel;
        std::error_code typeEc;
        if (e.is_directory(typeEc)) {
            std::error_code cec;
            fs::create_directories(target, cec);
        } else if (e.is_regular_file(typeEc)) {
            std::error_code cec;
            fs::create_directories(target.parent_path(), cec);
            std::error_code copyEc;
            fs::copy_file(e.path(), target, fs::copy_options::overwrite_existing, copyEc);
            if (copyEc) return false;
        }
    }
    return !ec;
}

static void RemoveTreeBestEffort(const std::wstring& dir) {
    for (int attempt = 0; attempt < 20; ++attempt) {
        std::error_code ec;
        fs::remove_all(fs::path(dir), ec);
        std::error_code ec2;
        if (!fs::exists(fs::path(dir), ec2)) return;
        Sleep(100);
    }
}

static std::wstring QuoteArg(const std::wstring& arg) {
    if (!arg.empty() && arg.find_first_of(L" \t\n\v\"") == std::wstring::npos) return arg;
    std::wstring r = L"\"";
    size_t backslashes = 0;
    for (wchar_t c : arg) {
        if (c == L'\\') {
            backslashes++;
        } else if (c == L'"') {
            r.append(backslashes * 2 + 1, L'\\');
            r.push_back(L'"');
            backslashes = 0;
        } else {
            r.append(backslashes, L'\\');
            backslashes = 0;
            r.push_back(c);
        }
    }
    r.append(backslashes * 2, L'\\');
    r.push_back(L'"');
    return r;
}

static void ShowError(const std::wstring& msg) {
    MessageBoxW(NULL, msg.c_str(), L"LiteNotepad", MB_ICONERROR | MB_OK);
}

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    std::vector<wchar_t> exeBuf(32768);
    DWORD n = GetModuleFileNameW(NULL, exeBuf.data(), (DWORD)exeBuf.size());
    if (n == 0 || n >= exeBuf.size()) {
        ShowError(L"Cannot locate executable");
        return 1;
    }
    fs::path outerExe(exeBuf.data());
    fs::path outerDir = outerExe.parent_path();

    HRSRC hr = FindResourceW(NULL, MAKEINTRESOURCEW(101), RT_RCDATA);
    if (!hr) {
        ShowError(L"Embedded payload not found");
        return 1;
    }
    DWORD payloadSize = SizeofResource(NULL, hr);
    HGLOBAL hg = LoadResource(NULL, hr);
    const Byte* payload = (const Byte*)LockResource(hg);
    if (!hg || !payload || payloadSize == 0) {
        ShowError(L"Embedded payload is invalid");
        return 1;
    }

    wchar_t tempBaseBuf[MAX_PATH + 2];
    DWORD tlen = GetTempPathW(MAX_PATH + 2, tempBaseBuf);
    if (tlen == 0 || tlen >= MAX_PATH + 2) {
        ShowError(L"Cannot resolve temp directory");
        return 1;
    }
    fs::path tempBase(tempBaseBuf);
    DWORD pid = GetCurrentProcessId();
    DWORD tick = GetTickCount();
    fs::path workDir;
    bool made = false;
    for (int i = 0; i < 50; ++i) {
        wchar_t name[128];
        wsprintfW(name, L"litenotepad_%lu_%lu_%d", pid, tick, i);
        workDir = tempBase / name;
        if (CreateDirectoryW(workDir.c_str(), NULL)) {
            made = true;
            break;
        }
        if (GetLastError() != ERROR_ALREADY_EXISTS) break;
    }
    if (!made) {
        ShowError(L"Cannot create temporary directory");
        return 1;
    }

    std::wstring err;
    if (!ExtractArchive(payload, payloadSize, workDir.wstring(), err)) {
        RemoveTreeBestEffort(workDir.wstring());
        ShowError(L"Failed to unpack application files: " + err);
        return 1;
    }

    fs::path outerPlugins = outerDir / L"plugins";
    std::error_code pec;
    if (fs::exists(outerPlugins, pec) && fs::is_directory(outerPlugins, pec)) {
        if (!CopyTree(outerPlugins, workDir / L"plugins")) {
            RemoveTreeBestEffort(workDir.wstring());
            ShowError(L"Failed to copy plugins");
            return 1;
        }
    }

    fs::path innerExe = workDir / L"Notepad.exe";
    int argc = 0;
    LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    std::wstring cmd = QuoteArg(innerExe.wstring());
    if (argv) {
        for (int i = 1; i < argc; ++i) {
            cmd.push_back(L' ');
            cmd.append(QuoteArg(argv[i]));
        }
        LocalFree(argv);
    }
    std::vector<wchar_t> cmdBuf(cmd.begin(), cmd.end());
    cmdBuf.push_back(L'\0');

    STARTUPINFOW si;
    memset(&si, 0, sizeof(si));
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi;
    memset(&pi, 0, sizeof(pi));
    if (!CreateProcessW(innerExe.c_str(), cmdBuf.data(), NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) {
        DWORD e = GetLastError();
        RemoveTreeBestEffort(workDir.wstring());
        ShowError(L"Failed to start application (error " + std::to_wstring(e) + L")");
        return 1;
    }

    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD exitCode = 1;
    GetExitCodeProcess(pi.hProcess, &exitCode);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    RemoveTreeBestEffort(workDir.wstring());
    return (int)exitCode;
}