#define NOMINMAX
#include <string>
#include <vector>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <filesystem>
#include <unordered_set>
#include <mutex>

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

struct NpBinaryOp {
    int type = 0;
    int64_t offset = 0;
    std::vector<unsigned char> old_data;
    std::vector<unsigned char> new_data;
};

struct NpBinaryBuffer {
    std::vector<unsigned char> data;
    std::vector<NpBinaryOp> undo_stack;
    std::vector<NpBinaryOp> redo_stack;
    int64_t sel_offset = 0;
    int sel_nibble = 0;
    int active_col = 0;
    bool modified = false;
    std::string path;
};

static std::mutex g_np_bin_live_mutex;
static std::unordered_set<void*> g_np_bin_live_handles;

static bool np_bin_read_file(const char* path, std::vector<unsigned char>& out) {
    if (!path) return false;
    std::ifstream file;
#ifdef _WIN32
    try {
        file.open(std::filesystem::u8path(path), std::ios::binary | std::ios::ate);
    } catch (...) { return false; }
#else
    file.open(path, std::ios::binary | std::ios::ate);
#endif
    if (!file) return false;
    std::streamoff size = file.tellg();
    if (size < 0) return false;
    file.seekg(0, std::ios::beg);
    try {
        out.resize((size_t)size);
    } catch (const std::bad_alloc&) {
        return false;
    }
    if (size > 0 && !file.read((char*)out.data(), (std::streamsize)size)) return false;
    return true;
}

static bool np_bin_write_file(const char* path, const std::vector<unsigned char>& data) {
    if (!path) return false;
    std::ofstream file;
#ifdef _WIN32
    try {
        file.open(std::filesystem::u8path(path), std::ios::binary | std::ios::trunc);
    } catch (...) { return false; }
#else
    file.open(path, std::ios::binary | std::ios::trunc);
#endif
    if (!file) return false;
    if (!data.empty()) file.write((const char*)data.data(), (std::streamsize)data.size());
    return file.good();
}

static bool np_bin_set_byte_impl(NpBinaryBuffer* b, int64_t off, int value, bool coalesce) {
    if (!b || off < 0 || off >= (int64_t)b->data.size()) return false;
    unsigned char newv = (unsigned char)(value & 0xFF);
    unsigned char old = b->data[(size_t)off];
    if (old == newv) return false;
    b->data[(size_t)off] = newv;
    if (!b->undo_stack.empty()) {
        NpBinaryOp& top = b->undo_stack.back();
        if (top.type == 1 && top.offset == off && top.new_data.size() == 1) {
            top.new_data[0] = newv;
        } else if (coalesce && top.type == 0 && top.offset == off && top.new_data.size() == 1) {
            top.new_data[0] = newv;
        } else {
            NpBinaryOp op;
            op.type = 0;
            op.offset = off;
            op.old_data.push_back(old);
            op.new_data.push_back(newv);
            b->undo_stack.push_back(std::move(op));
        }
    } else {
        NpBinaryOp op;
        op.type = 0;
        op.offset = off;
        op.old_data.push_back(old);
        op.new_data.push_back(newv);
        b->undo_stack.push_back(std::move(op));
    }
    b->redo_stack.clear();
    b->modified = true;
    return true;
}

EXPORT void* np_bin_create() {
    NpBinaryBuffer* buffer = nullptr;
    try {
        buffer = new NpBinaryBuffer();
    } catch (...) {
        return nullptr;
    }
    std::lock_guard<std::mutex> lock(g_np_bin_live_mutex);
    g_np_bin_live_handles.insert((void*)buffer);
    return (void*)buffer;
}

EXPORT void np_bin_destroy(void* handle) {
    if (!handle) return;
    {
        std::lock_guard<std::mutex> lock(g_np_bin_live_mutex);
        auto it = g_np_bin_live_handles.find(handle);
        if (it == g_np_bin_live_handles.end()) return;
        g_np_bin_live_handles.erase(it);
    }
    delete (NpBinaryBuffer*)handle;
}

EXPORT int np_bin_load(void* handle, const char* path) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b || !path) return 0;
    std::vector<unsigned char> data;
    if (!np_bin_read_file(path, data)) return 0;
    b->data = std::move(data);
    b->undo_stack.clear();
    b->redo_stack.clear();
    b->sel_offset = 0;
    b->sel_nibble = 0;
    b->active_col = 0;
    b->modified = false;
    b->path = path;
    return 1;
}

EXPORT int np_bin_save(void* handle, const char* path) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b || !path) return 0;
    if (!np_bin_write_file(path, b->data)) return 0;
    b->path = path;
    b->undo_stack.clear();
    b->redo_stack.clear();
    b->modified = false;
    return 1;
}

EXPORT int64_t np_bin_size(void* handle) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    return b ? (int64_t)b->data.size() : 0;
}

EXPORT int np_bin_get_byte(void* handle, int64_t offset) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b || offset < 0 || offset >= (int64_t)b->data.size()) return -1;
    return (int)b->data[(size_t)offset];
}

EXPORT char* np_bin_get_data(void* handle, int* out_len) {
    if (out_len) *out_len = 0;
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b) return nullptr;
    std::string s;
    try {
        s.assign((const char*)b->data.data(), b->data.size());
    } catch (...) {
        return nullptr;
    }
    return dup_string(s, out_len);
}

EXPORT int np_bin_set_byte(void* handle, int64_t offset, int value) {
    return np_bin_set_byte_impl((NpBinaryBuffer*)handle, offset, value, false) ? 1 : 0;
}

EXPORT void np_bin_set_cursor(void* handle, int64_t offset, int nibble, int col) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b) return;
    int64_t sz = (int64_t)b->data.size();
    if (offset < 0) offset = 0;
    if (offset > sz) offset = sz;
    b->sel_offset = offset;
    b->sel_nibble = nibble ? 1 : 0;
    b->active_col = col ? 1 : 0;
}

EXPORT void np_bin_get_state(void* handle, int64_t* out_size, int64_t* out_offset,
                             int* out_nibble, int* out_col, int* out_modified,
                             int* out_undo, int* out_redo) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b) {
        if (out_size) *out_size = 0;
        if (out_offset) *out_offset = 0;
        if (out_nibble) *out_nibble = 0;
        if (out_col) *out_col = 0;
        if (out_modified) *out_modified = 0;
        if (out_undo) *out_undo = 0;
        if (out_redo) *out_redo = 0;
        return;
    }
    if (out_size) *out_size = (int64_t)b->data.size();
    if (out_offset) *out_offset = b->sel_offset;
    if (out_nibble) *out_nibble = b->sel_nibble;
    if (out_col) *out_col = b->active_col;
    if (out_modified) *out_modified = b->modified ? 1 : 0;
    if (out_undo) *out_undo = (int)b->undo_stack.size();
    if (out_redo) *out_redo = (int)b->redo_stack.size();
}

EXPORT int np_bin_input_hex(void* handle, int digit) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b || digit < 0 || digit > 15) return 0;
    int64_t off = b->sel_offset;
    int64_t sz = (int64_t)b->data.size();
    if (off < 0) off = 0;
    if (off > sz) off = sz;
    if (off >= sz) {
        try {
            b->data.push_back(0);
        } catch (...) {
            return 0;
        }
        NpBinaryOp op;
        op.type = 1;
        op.offset = off;
        op.new_data.push_back(0);
        b->undo_stack.push_back(std::move(op));
        b->redo_stack.clear();
        b->modified = true;
        b->sel_offset = off;
        b->sel_nibble = 0;
    }
    unsigned char old = b->data[(size_t)off];
    if (b->sel_nibble == 0) {
        unsigned char nv = (unsigned char)((old & 0x0F) | ((digit & 0x0F) << 4));
        np_bin_set_byte_impl(b, off, nv, false);
        b->sel_nibble = 1;
    } else {
        unsigned char nv = (unsigned char)((old & 0xF0) | (digit & 0x0F));
        np_bin_set_byte_impl(b, off, nv, true);
        b->sel_nibble = 0;
        int64_t next = off + 1;
        int64_t newsz = (int64_t)b->data.size();
        if (next > newsz) next = newsz;
        b->sel_offset = next;
    }
    return 1;
}

EXPORT int np_bin_input_ascii(void* handle, int ch) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b) return 0;
    int64_t off = b->sel_offset;
    int64_t sz = (int64_t)b->data.size();
    if (off < 0) off = 0;
    if (off > sz) off = sz;
    unsigned char val = (unsigned char)(ch & 0xFF);
    if (off >= sz) {
        try {
            b->data.push_back(val);
        } catch (...) {
            return 0;
        }
        NpBinaryOp op;
        op.type = 1;
        op.offset = off;
        op.new_data.push_back(val);
        b->undo_stack.push_back(std::move(op));
        b->redo_stack.clear();
        b->modified = true;
    } else {
        np_bin_set_byte_impl(b, off, val, false);
    }
    b->sel_nibble = 0;
    int64_t newsz = (int64_t)b->data.size();
    b->sel_offset = std::min(off + 1, newsz);
    return 1;
}

EXPORT int np_bin_insert_byte(void* handle) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b) return 0;
    int64_t off = b->sel_offset;
    int64_t sz = (int64_t)b->data.size();
    if (off < 0) off = 0;
    if (off > sz) off = sz;
    try {
        b->data.insert(b->data.begin() + (std::ptrdiff_t)off, (unsigned char)0);
    } catch (...) {
        return 0;
    }
    NpBinaryOp op;
    op.type = 1;
    op.offset = off;
    op.new_data.push_back(0);
    b->undo_stack.push_back(std::move(op));
    b->redo_stack.clear();
    b->sel_offset = off;
    b->sel_nibble = 0;
    b->modified = true;
    return 1;
}

EXPORT int np_bin_delete_byte(void* handle) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b || b->data.empty()) return 0;
    int64_t off = b->sel_offset;
    int64_t sz = (int64_t)b->data.size();
    if (off < 0) off = 0;
    if (off >= sz) off = sz - 1;
    unsigned char removed = b->data[(size_t)off];
    try {
        b->data.erase(b->data.begin() + (std::ptrdiff_t)off);
    } catch (...) {
        return 0;
    }
    NpBinaryOp op;
    op.type = 2;
    op.offset = off;
    op.old_data.push_back(removed);
    b->undo_stack.push_back(std::move(op));
    b->redo_stack.clear();
    int64_t newsz = (int64_t)b->data.size();
    b->sel_offset = std::min(off, newsz);
    b->sel_nibble = 0;
    b->modified = true;
    return 1;
}

EXPORT int np_bin_undo(void* handle) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b || b->undo_stack.empty()) return 0;
    NpBinaryOp op = b->undo_stack.back();
    b->undo_stack.pop_back();
    int64_t sz = (int64_t)b->data.size();
    try {
        if (op.type == 0) {
            if (op.offset >= 0 && op.offset < sz && !op.old_data.empty()) {
                b->data[(size_t)op.offset] = op.old_data[0];
            }
        } else if (op.type == 1) {
            int64_t count = (int64_t)op.new_data.size();
            if (op.offset >= 0 && op.offset <= sz) {
                int64_t end = std::min(op.offset + count, sz);
                if (end > op.offset) {
                    b->data.erase(b->data.begin() + (std::ptrdiff_t)op.offset,
                                  b->data.begin() + (std::ptrdiff_t)end);
                }
            }
        } else if (op.type == 2) {
            if (op.offset >= 0 && op.offset <= (int64_t)b->data.size()) {
                b->data.insert(b->data.begin() + (std::ptrdiff_t)op.offset,
                               op.old_data.begin(), op.old_data.end());
            }
        } else if (op.type == 3) {
            b->data = op.old_data;
        }
    } catch (...) {
        return 0;
    }
    b->redo_stack.push_back(std::move(op));
    b->sel_offset = std::min(std::max<int64_t>(0, b->sel_offset), (int64_t)b->data.size());
    b->sel_nibble = 0;
    b->modified = !b->undo_stack.empty();
    return 1;
}

EXPORT int np_bin_redo(void* handle) {
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b || b->redo_stack.empty()) return 0;
    NpBinaryOp op = b->redo_stack.back();
    b->redo_stack.pop_back();
    int64_t sz = (int64_t)b->data.size();
    try {
        if (op.type == 0) {
            if (op.offset >= 0 && op.offset < sz && !op.new_data.empty()) {
                b->data[(size_t)op.offset] = op.new_data[0];
            }
        } else if (op.type == 1) {
            if (op.offset >= 0 && op.offset <= (int64_t)b->data.size()) {
                b->data.insert(b->data.begin() + (std::ptrdiff_t)op.offset,
                               op.new_data.begin(), op.new_data.end());
            }
        } else if (op.type == 2) {
            int64_t count = (int64_t)op.old_data.size();
            if (op.offset >= 0 && op.offset <= sz) {
                int64_t end = std::min(op.offset + count, sz);
                if (end > op.offset) {
                    b->data.erase(b->data.begin() + (std::ptrdiff_t)op.offset,
                                  b->data.begin() + (std::ptrdiff_t)end);
                }
            }
        } else if (op.type == 3) {
            b->data = op.new_data;
        }
    } catch (...) {
        return 0;
    }
    b->sel_offset = std::min(std::max<int64_t>(0, b->sel_offset), (int64_t)b->data.size());
    b->sel_nibble = 0;
    b->undo_stack.push_back(std::move(op));
    b->modified = true;
    return 1;
}

EXPORT char* np_bin_render_rows(void* handle, int start_row, int row_count, int bytes_per_row, int* out_len) {
    if (out_len) *out_len = 0;
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b || bytes_per_row <= 0 || bytes_per_row > 64) return nullptr;
    if (start_row < 0) start_row = 0;
    if (row_count < 0) row_count = 0;
    if (row_count > 1000) row_count = 1000;
    static const char* HEX = "0123456789ABCDEF";
    std::string out = "[";
    bool first_row = true;
    int64_t size = (int64_t)b->data.size();
    for (int r = 0; r < row_count; r++) {
        int64_t row = (int64_t)start_row + r;
        int64_t base = row * (int64_t)bytes_per_row;
        if (base >= size) break;
        if (!first_row) out += ",";
        first_row = false;
        std::string hexs, asciis;
        hexs.reserve((size_t)bytes_per_row * 3);
        asciis.reserve((size_t)bytes_per_row);
        for (int i = 0; i < bytes_per_row; i++) {
            int64_t off = base + i;
            if (off >= size) break;
            if (i) {
                hexs += ' ';
                if (bytes_per_row == 16 && i == 8) hexs += ' ';
            }
            unsigned char v = b->data[(size_t)off];
            hexs += HEX[v >> 4];
            hexs += HEX[v & 15];
            asciis += (v >= 32 && v <= 126) ? (char)v : '.';
        }
        out += "[" + std::to_string(base) + ",\"";
        out += np_json_escape(hexs);
        out += "\",\"";
        out += np_json_escape(asciis);
        out += "\"]";
    }
    out += "]";
    return dup_string(out, out_len);
}

static bool np_parse_hex_bytes(const char* s, int len, std::vector<unsigned char>& out, bool allow_empty) {
    out.clear();
    if (!s) return false;
    if (len < 0) len = (int)strlen(s);
    int hi = -1;
    for (int i = 0; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == ',' || c == '_') continue;
        int nib = -1;
        if (c >= '0' && c <= '9') nib = c - '0';
        else if (c >= 'a' && c <= 'f') nib = c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') nib = c - 'A' + 10;
        else return false;
        if (hi < 0) hi = nib;
        else {
            out.push_back((unsigned char)((hi << 4) | nib));
            hi = -1;
        }
    }
    if (hi >= 0) return false;
    return allow_empty || !out.empty();
}

static bool np_bin_prepare_pattern(const char* query, int qlen, int mode,
                                   std::vector<unsigned char>& out, bool allow_empty) {
    out.clear();
    if (!query) return false;
    if (qlen < 0) qlen = (int)strlen(query);
    if (mode == 0) return np_parse_hex_bytes(query, qlen, out, allow_empty);
    out.assign((const unsigned char*)query, (const unsigned char*)query + qlen);
    return allow_empty || !out.empty();
}

static bool np_bin_match_at(const std::vector<unsigned char>& data, size_t pos,
                            const std::vector<unsigned char>& pat, bool ci) {
    if (pos + pat.size() > data.size()) return false;
    if (!ci) return memcmp(data.data() + pos, pat.data(), pat.size()) == 0;
    for (size_t i = 0; i < pat.size(); i++) {
        unsigned char a = data[pos + i];
        unsigned char b = pat[i];
        if (a >= 'A' && a <= 'Z') a = (unsigned char)(a - 'A' + 'a');
        if (b >= 'A' && b <= 'Z') b = (unsigned char)(b - 'A' + 'a');
        if (a != b) return false;
    }
    return true;
}

EXPORT char* np_bin_find_all(void* handle, const char* query, int query_len,
                             int mode, int match_case, int* out_len) {
    if (out_len) *out_len = 0;
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b) return nullptr;
    std::vector<unsigned char> pat;
    if (!np_bin_prepare_pattern(query, query_len, mode, pat, false)) {
        std::string err = "{\"ok\":false,\"error\":\"invalid pattern\",\"length\":0,\"matches\":[]}";
        return dup_string(err, out_len);
    }
    std::vector<int64_t> matches;
    if (!pat.empty()) {
        size_t pos = 0;
        size_t n = b->data.size();
        bool ci = (mode == 1 && !match_case);
        while (pos + pat.size() <= n) {
            if (np_bin_match_at(b->data, pos, pat, ci)) {
                matches.push_back((int64_t)pos);
                if (matches.size() >= 100000) break;
                pos += pat.size();
            } else {
                pos++;
            }
        }
    }
    std::string out = "{\"ok\":true,\"length\":" + std::to_string(pat.size()) + ",\"matches\":[";
    for (size_t i = 0; i < matches.size(); i++) {
        if (i) out += ',';
        out += std::to_string(matches[i]);
    }
    out += "]}";
    return dup_string(out, out_len);
}

EXPORT int np_bin_replace_all(void* handle, const char* query, int query_len,
                              const char* replacement, int repl_len,
                              int mode, int match_case, int* out_count) {
    if (out_count) *out_count = -1;
    NpBinaryBuffer* b = (NpBinaryBuffer*)handle;
    if (!b) return 0;
    std::vector<unsigned char> pat, rep;
    if (!np_bin_prepare_pattern(query, query_len, mode, pat, false)) return 0;
    if (!np_bin_prepare_pattern(replacement ? replacement : "", repl_len, mode, rep, true)) return 0;
    if (pat.empty()) {
        if (out_count) *out_count = 0;
        return 1;
    }
    try {
        std::vector<unsigned char> newdata;
        newdata.reserve(b->data.size());
        size_t pos = 0, last = 0, n = b->data.size();
        bool ci = (mode == 1 && !match_case);
        int count = 0;
        int64_t first_off = -1;
        while (pos + pat.size() <= n) {
            if (np_bin_match_at(b->data, pos, pat, ci)) {
                newdata.insert(newdata.end(), b->data.begin() + (std::ptrdiff_t)last,
                               b->data.begin() + (std::ptrdiff_t)pos);
                newdata.insert(newdata.end(), rep.begin(), rep.end());
                if (first_off < 0) first_off = (int64_t)pos;
                count++;
                pos += pat.size();
                last = pos;
            } else {
                pos++;
            }
        }
        if (count == 0) {
            if (out_count) *out_count = 0;
            return 1;
        }
        newdata.insert(newdata.end(), b->data.begin() + (std::ptrdiff_t)last, b->data.end());
        NpBinaryOp op;
        op.type = 3;
        op.offset = first_off;
        op.old_data = std::move(b->data);
        op.new_data = std::move(newdata);
        b->data = op.new_data;
        b->undo_stack.push_back(std::move(op));
        b->redo_stack.clear();
        b->sel_offset = std::min(std::max<int64_t>(0, first_off), (int64_t)b->data.size());
        b->sel_nibble = 0;
        b->modified = true;
        if (out_count) *out_count = count;
        return 1;
    } catch (...) {
        return 0;
    }
}

EXPORT int np_is_binary_file(const char* path) {
    if (!path) return 0;
    std::ifstream file;
#ifdef _WIN32
    try {
        file.open(std::filesystem::u8path(path), std::ios::binary);
    } catch (...) { return 0; }
#else
    file.open(path, std::ios::binary);
#endif
    if (!file) return 0;
    char buf[8192];
    file.read(buf, sizeof(buf));
    std::streamsize n = file.gcount();
    if (n <= 0) return 0;
    const unsigned char* u = (const unsigned char*)buf;
    if (n >= 2 && ((u[0] == 0xFF && u[1] == 0xFE) || (u[0] == 0xFE && u[1] == 0xFF))) return 0;
    const char* dot = strrchr(path, '.');
    if (dot) {
        std::string ext(dot);
        for (char& c : ext) c = (char)std::tolower((unsigned char)c);
        static const std::unordered_set<std::string> exts = {
            ".bin", ".dat", ".exe", ".dll", ".sys", ".obj", ".o", ".lib", ".a", ".so",
            ".dylib", ".class", ".pyc", ".pyo", ".wasm", ".zip", ".7z", ".rar", ".gz",
            ".tar", ".bz2", ".xz", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico",
            ".webp", ".tif", ".tiff", ".pdf", ".docx", ".xlsx", ".pptx", ".mp3",
            ".wav", ".flac", ".ogg", ".mp4", ".mkv", ".avi", ".mov", ".ttf", ".otf",
            ".woff", ".woff2", ".db", ".sqlite", ".sqlite3", ".lnk", ".res", ".pdb"
        };
        if (exts.find(ext) != exts.end()) return 1;
    }
    if (memchr(buf, 0, (size_t)n) != nullptr) return 1;
    int controls = 0;
    for (std::streamsize i = 0; i < n; i++) {
        unsigned char c = u[i];
        if (c < 32 && c != 9 && c != 10 && c != 12 && c != 13) controls++;
    }
    return ((double)controls / (double)n) > 0.10 ? 1 : 0;
}

struct NpMagicSig {
    const char* sig;
    size_t len;
    const char* label;
};

static const NpMagicSig kBinaryMagic[] = {
    {"\x89" "PNG\r\n\x1a\n", 8, "PNG image"},
    {"\xff\xd8\xff", 3, "JPEG image"},
    {"GIF87a", 6, "GIF image"},
    {"GIF89a", 6, "GIF image"},
    {"BM", 2, "BMP image"},
    {"II*\x00", 4, "TIFF image"},
    {"MM\x00*", 4, "TIFF image"},
    {"\x00\x00\x01\x00", 4, "ICO icon"},
    {"%PDF-", 5, "PDF document"},
    {"PK\x03\x04", 4, "ZIP archive"},
    {"PK\x05\x06", 4, "ZIP archive (empty)"},
    {"PK\x07\x08", 4, "ZIP archive (spanned)"},
    {"7z\xbc\xaf\x27\x1c", 6, "7-Zip archive"},
    {"Rar!\x1a\x07", 6, "RAR archive"},
    {"\x1f\x8b", 2, "GZIP compressed"},
    {"BZh", 3, "BZIP2 compressed"},
    {"\xfd" "7zXZ\x00", 6, "XZ compressed"},
    {"\x28\xb5\x2f\xfd", 4, "Zstandard compressed"},
    {"OggS", 4, "OGG media"},
    {"fLaC", 4, "FLAC audio"},
    {"ID3", 3, "MP3 audio (ID3)"},
    {"SQLite format 3\x00", 16, "SQLite database"},
    {"\x7f" "ELF", 4, "ELF executable"},
    {"\xca\xfe\xba\xbe", 4, "Java class / Mach-O fat binary"},
    {"\xfe\xed\xfa\xce", 4, "Mach-O executable"},
    {"\xfe\xed\xfa\xcf", 4, "Mach-O executable"},
    {"\xce\xfa\xed\xfe", 4, "Mach-O executable"},
    {"\xcf\xfa\xed\xfe", 4, "Mach-O executable"},
    {"\x00" "asm", 4, "WebAssembly module"},
    {"regf", 4, "Windows registry hive"},
    {"L\x00\x00\x00\x01\x14\x02\x00", 8, "Windows shortcut (.lnk)"},
    {"wOFF", 4, "WOFF font"},
    {"wOF2", 4, "WOFF2 font"},
    {"OTTO", 4, "OpenType font"},
    {"\x00\x01\x00\x00\x00", 5, "TrueType font"},
    {"\x1a" "E\xdf\xa3", 4, "Matroska / WebM media"},
};

static bool np_head_starts(const char* head, int head_len, const char* sig, size_t sig_len) {
    return (size_t)head_len >= sig_len && memcmp(head, sig, sig_len) == 0;
}

EXPORT const char* np_detect_binary_format(const char* data, int len) {
    if (!data || len <= 0) return "Empty file";
    int head_len = len < 64 ? len : 64;
    const char* head = data;
    if (np_head_starts(head, head_len, "\xef\xbb\xbf", 3)) return "UTF-8 text (BOM)";
    if (np_head_starts(head, head_len, "\xff\xfe\x00\x00", 4) ||
        np_head_starts(head, head_len, "\x00\x00\xfe\xff", 4)) return "UTF-32 text";
    if (np_head_starts(head, head_len, "\xff\xfe", 2) ||
        np_head_starts(head, head_len, "\xfe\xff", 2)) return "UTF-16 text";
    if (head_len >= 2 && head[0] == 'M' && head[1] == 'Z') return "Windows executable (MZ/PE)";
    for (const auto& mag : kBinaryMagic) {
        if (np_head_starts(head, head_len, mag.sig, mag.len)) return mag.label;
    }
    if (head_len >= 12 && memcmp(head, "RIFF", 4) == 0) {
        if (memcmp(head + 8, "WEBP", 4) == 0) return "WebP image";
        if (memcmp(head + 8, "WAVE", 4) == 0) return "WAV audio";
        if (memcmp(head + 8, "AVI ", 4) == 0) return "AVI video";
        return "RIFF container";
    }
    if (head_len >= 12 && memcmp(head + 4, "ftyp", 4) == 0) {
        const char* brand = head + 8;
        if (memcmp(brand, "heic", 4) == 0 || memcmp(brand, "heix", 4) == 0 ||
            memcmp(brand, "mif1", 4) == 0 || memcmp(brand, "msf1", 4) == 0) return "HEIF image";
        if (memcmp(brand, "avif", 4) == 0 || memcmp(brand, "avis", 4) == 0) return "AVIF image";
        return "MP4 / ISO media";
    }
    int text_bytes = 0;
    for (int i = 0; i < head_len; i++) {
        unsigned char c = (unsigned char)head[i];
        if ((c >= 32 && c < 127) || c == 9 || c == 10 || c == 13) text_bytes++;
    }
    if (head_len > 0 && (double)text_bytes / (double)head_len >= 0.9) return "Text data";
    return "Binary data";
}

EXPORT double np_binary_entropy(const char* data, int len) {
    if (!data || len <= 0) return 0.0;
    int counts[256] = {0};
    const unsigned char* u = (const unsigned char*)data;
    for (int i = 0; i < len; i++) counts[u[i]]++;
    double entropy = 0.0;
    for (int i = 0; i < 256; i++) {
        if (counts[i]) {
            double p = (double)counts[i] / (double)len;
            entropy -= p * std::log2(p);
        }
    }
    return entropy;
}

static std::string np_comma_group(long long value) {
    std::string digits = std::to_string(value);
    std::string out;
    int n = (int)digits.size();
    for (int i = 0; i < n; i++) {
        if (i > 0 && (n - i) % 3 == 0) out.push_back(',');
        out.push_back(digits[i]);
    }
    return out;
}

EXPORT char* np_format_byte_size(long long size) {
    if (size < 0) size = 0;
    if (size < 1024) return dup_string(np_comma_group(size) + " bytes", nullptr);
    static const char* units[] = {"KB", "MB", "GB", "TB", "PB"};
    double value = (double)size;
    int index = -1;
    while (value >= 1024.0 && index < 4) {
        value /= 1024.0;
        index++;
    }
    char num[64];
    snprintf(num, sizeof(num), "%.1f", value);
    std::string out = np_comma_group(size) + " bytes (" + num + " " + units[index] + ")";
    return dup_string(out, nullptr);
}

EXPORT char* np_format_binary_guid(const char* data, int len) {
    if (!data || len < 16) return dup_string("--", nullptr);
    const unsigned char* u = (const unsigned char*)data;
    unsigned int d1 = (unsigned int)u[0] | ((unsigned int)u[1] << 8) |
                      ((unsigned int)u[2] << 16) | ((unsigned int)u[3] << 24);
    unsigned int d2 = (unsigned int)u[4] | ((unsigned int)u[5] << 8);
    unsigned int d3 = (unsigned int)u[6] | ((unsigned int)u[7] << 8);
    char buf[80];
    snprintf(buf, sizeof(buf),
             "{%08X-%04X-%04X-%02X%02X-%02X%02X%02X%02X%02X%02X}",
             d1, d2, d3,
             u[8], u[9], u[10], u[11], u[12], u[13], u[14], u[15]);
    return dup_string(buf, nullptr);
}

static void np_append_utf8_cp(std::string& out, unsigned int cp) {
    if (cp < 0x80) {
        out.push_back((char)cp);
    } else if (cp < 0x800) {
        out.push_back((char)(0xC0 | (cp >> 6)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    } else {
        out.push_back((char)(0xE0 | (cp >> 12)));
        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back((char)(0x80 | (cp & 0x3F)));
    }
}

EXPORT char* np_binary_decode_ascii(const char* data, int len, int limit) {
    if (!data || len <= 0) return dup_string("--", nullptr);
    if (limit <= 0) limit = 32;
    std::string out;
    int items = 0;
    const unsigned char* u = (const unsigned char*)data;
    for (int i = 0; i < len; i++) {
        unsigned char b = u[i];
        if ((b >= 32 && b < 127) || b >= 160) {
            np_append_utf8_cp(out, b);
        } else if (b == 9) {
            out += "\\t";
        } else if (b == 10) {
            out += "\\n";
        } else if (b == 13) {
            out += "\\r";
        } else {
            char esc[8];
            snprintf(esc, sizeof(esc), "\\x%02X", b);
            out += esc;
        }
        items++;
        if (items >= limit) {
            out += "\xE2\x80\xA6";
            break;
        }
    }
    return dup_string(out, nullptr);
}
