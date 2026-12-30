#define NOMINMAX
#include <string>
#include <vector>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <cctype>
#include <cstdlib>
#include <cmath>
#include <unordered_map>
#include <utility>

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
static bool np_myers_diff_hashes(const std::vector<size_t>& a, const std::vector<size_t>& b,
                                 int n, int m, int max_d,
                                 std::vector<std::pair<char, int>>& script) {
    if (n == 0 && m == 0) return true;
    int limit = max_d;
    if (limit > n + m) limit = n + m;
    int offset = limit + 1;
    int vsize = 2 * limit + 3;
    std::vector<int> v(vsize, 0);
    std::vector<std::vector<int>> trace;
    trace.reserve((size_t)limit + 1);
    int found_d = -1;
    for (int d = 0; d <= limit; d++) {
        trace.push_back(v);
        for (int k = -d; k <= d; k += 2) {
            int idx = k + offset;
            int x;
            if (k == -d || (k != d && v[idx - 1] < v[idx + 1])) x = v[idx + 1];
            else x = v[idx - 1] + 1;
            int y = x - k;
            while (x < n && y < m && a[(size_t)x] == b[(size_t)y]) { x++; y++; }
            v[idx] = x;
            if (x >= n && y >= m) { found_d = d; break; }
        }
        if (found_d >= 0) break;
    }
    if (found_d < 0) return false;
    std::vector<char> ops;
    ops.reserve((size_t)(n + m));
    int x = n, y = m;
    for (int d = found_d; d > 0; d--) {
        const std::vector<int>& pv = trace[(size_t)d];
        int k = x - y;
        int idx = k + offset;
        int prev_k;
        if (k == -d || (k != d && pv[idx - 1] < pv[idx + 1])) prev_k = k + 1;
        else prev_k = k - 1;
        int prev_x = pv[prev_k + offset];
        int prev_y = prev_x - prev_k;
        while (x > prev_x && y > prev_y) { x--; y--; ops.push_back('k'); }
        if (x == prev_x) { y--; ops.push_back('i'); }
        else { x--; ops.push_back('d'); }
    }
    while (x > 0 && y > 0) { x--; y--; ops.push_back('k'); }
    while (x > 0) { x--; ops.push_back('d'); }
    while (y > 0) { y--; ops.push_back('i'); }
    std::reverse(ops.begin(), ops.end());
    int ai = 0, bi = 0;
    for (char op : ops) {
        if (op == 'k') { script.push_back({' ', ai}); ai++; bi++; }
        else if (op == 'd') { script.push_back({'-', ai}); ai++; }
        else { script.push_back({'+', bi}); bi++; }
    }
    return true;
}
static void np_patience_diff(const std::vector<size_t>& a, int as, int ae,
                             const std::vector<size_t>& b, int bs, int be,
                             std::vector<std::pair<char, int>>& script, int depth) {
    int n = ae - as, m = be - bs;
    if (n <= 0) {
        for (int j = bs; j < be; j++) script.push_back({'+', j});
        return;
    }
    if (m <= 0) {
        for (int i = as; i < ae; i++) script.push_back({'-', i});
        return;
    }
    if ((int64_t)n * (int64_t)m <= 1000000LL) {
        np_hirschberg(a, as, ae, b, bs, be, script);
        return;
    }
    std::vector<std::pair<int, int>> anchors;
    if (depth > 0) {
        std::unordered_map<size_t, int> ca, cb, pa, pb;
        ca.reserve((size_t)n * 2 + 1);
        cb.reserve((size_t)m * 2 + 1);
        for (int i = as; i < ae; i++) { ca[a[(size_t)i]]++; pa[a[(size_t)i]] = i; }
        for (int j = bs; j < be; j++) { cb[b[(size_t)j]]++; pb[b[(size_t)j]] = j; }
        std::vector<std::pair<int, int>> cand;
        for (int i = as; i < ae; i++) {
            size_t h = a[(size_t)i];
            if (ca[h] == 1 && cb[h] == 1 && pa[h] == i) cand.push_back({i, pb[h]});
        }
        if (!cand.empty()) {
            int k = (int)cand.size();
            std::vector<int> tail_val, tails_idx, prev((size_t)k, -1);
            tail_val.reserve((size_t)k);
            tails_idx.reserve((size_t)k);
            for (int i = 0; i < k; i++) {
                int v = cand[(size_t)i].second;
                auto it = std::lower_bound(tail_val.begin(), tail_val.end(), v);
                int pos = (int)(it - tail_val.begin());
                if (it == tail_val.end()) {
                    tail_val.push_back(v);
                    tails_idx.push_back(i);
                } else {
                    *it = v;
                    tails_idx[(size_t)pos] = i;
                }
                prev[(size_t)i] = pos > 0 ? tails_idx[(size_t)(pos - 1)] : -1;
            }
            int cur = tails_idx.empty() ? -1 : tails_idx.back();
            while (cur >= 0) {
                anchors.push_back(cand[(size_t)cur]);
                cur = prev[(size_t)cur];
            }
            std::reverse(anchors.begin(), anchors.end());
        }
    }
    if (!anchors.empty()) {
        int prev_a = as, prev_b = bs;
        for (const auto& an : anchors) {
            np_patience_diff(a, prev_a, an.first, b, prev_b, an.second, script, depth - 1);
            script.push_back({' ', an.first});
            prev_a = an.first + 1;
            prev_b = an.second + 1;
        }
        np_patience_diff(a, prev_a, ae, b, prev_b, be, script, depth - 1);
        return;
    }
    std::vector<size_t> sa((size_t)n), sb((size_t)m);
    for (int i = 0; i < n; i++) sa[(size_t)i] = a[(size_t)(as + i)];
    for (int j = 0; j < m; j++) sb[(size_t)j] = b[(size_t)(bs + j)];
    std::vector<std::pair<char, int>> mid;
    bool ok = false;
    try {
        ok = np_myers_diff_hashes(sa, sb, n, m, 2000, mid);
    } catch (...) {
        ok = false;
    }
    if (ok) {
        for (auto& pr : mid) pr.second += (pr.first == '+' ? bs : as);
        script.insert(script.end(), mid.begin(), mid.end());
    } else {
        for (int i = as; i < ae; i++) script.push_back({'-', i});
        for (int j = bs; j < be; j++) script.push_back({'+', j});
    }
}

struct NpDiffEntry {
    char op;
    std::string line;
};

static std::vector<NpDiffEntry> np_build_diff_entries(const std::string& text1, const std::string& text2) {
    std::vector<std::string> A = split_string_lines(text1);
    std::vector<std::string> B = split_string_lines(text2);
    int N = (int)A.size(), M = (int)B.size();
    std::vector<NpDiffEntry> out;
    if (N == 0 && M == 0) return out;
    int p = 0;
    while (p < N && p < M && A[(size_t)p] == B[(size_t)p]) p++;
    int s = 0;
    while (s < N - p && s < M - p && A[(size_t)(N - 1 - s)] == B[(size_t)(M - 1 - s)]) s++;
    int na = N - p - s, nb = M - p - s;
    if (na < 0) na = 0;
    if (nb < 0) nb = 0;

    std::vector<size_t> ha((size_t)N), hb((size_t)M);
    std::hash<std::string> hasher;
    for (int i = 0; i < N; i++) ha[(size_t)i] = hasher(A[(size_t)i]);
    for (int j = 0; j < M; j++) hb[(size_t)j] = hasher(B[(size_t)j]);

    std::vector<std::pair<char, int>> script;
    script.reserve((size_t)(N + M));
    for (int i = 0; i < p; i++) script.push_back({' ', i});
    if (na > 0 || nb > 0) {
        std::vector<std::pair<char, int>> mid;
        np_patience_diff(ha, p, p + na, hb, p, p + nb, mid, 40);
        script.insert(script.end(), mid.begin(), mid.end());
    }
    for (int i = 0; i < s; i++) script.push_back({' ', N - s + i});

    out.reserve(script.size());
    for (auto& pr : script) {
        NpDiffEntry e;
        e.op = pr.first;
        if (pr.first == '+') e.line = B[(size_t)pr.second];
        else e.line = A[(size_t)pr.second];
        out.push_back(std::move(e));
    }
    return out;
}

EXPORT char* np_diff_text(const char* text1, const char* text2, int* out_len) {
    if (out_len) *out_len = 0;
    if (!text1 || !text2) return nullptr;
    std::vector<NpDiffEntry> entries = np_build_diff_entries(text1, text2);
    std::string out;
    out.reserve(strlen(text1) + strlen(text2) + entries.size() * 2 + 1024);
    for (const auto& e : entries) {
        out += e.op;
        out += ' ';
        out += e.line;
        out += '\n';
    }
    return dup_string(out, out_len);
}

EXPORT char* np_diff_view(const char* text1, const char* text2, int* out_len) {
    if (out_len) *out_len = 0;
    if (!text1 || !text2) return nullptr;
    std::vector<NpDiffEntry> entries = np_build_diff_entries(text1, text2);
    std::string a_text, b_text;
    std::vector<long long> map_a, map_b;
    std::vector<std::pair<int, int>> del_ranges, add_ranges;
    long long stats_added = 0, stats_deleted = 0, stats_modified = 0, stats_unchanged = 0, stats_hunks = 0;
    long long run_del = 0, run_add = 0;
    auto flush_change_run = [&]() {
        if (run_del > 0 || run_add > 0) {
            stats_hunks++;
            long long paired = std::min(run_del, run_add);
            stats_modified += paired;
            stats_deleted += run_del - paired;
            stats_added += run_add - paired;
            run_del = 0;
            run_add = 0;
        }
    };
    a_text.reserve(strlen(text1) + entries.size() + 16);
    b_text.reserve(strlen(text2) + entries.size() + 16);
    map_a.reserve(entries.size());
    map_b.reserve(entries.size());
    long long na = 0, nb = 0;
    int line_no = 1;
    int del_start = -1, add_start = -1;
    for (const auto& e : entries) {
        if (e.op == '-') {
            run_del++;
            na++;
            map_a.push_back(na);
            map_b.push_back(-1);
            a_text += e.line;
            a_text += '\n';
            b_text += '\n';
            if (del_start < 0) del_start = line_no;
            if (add_start >= 0) {
                add_ranges.push_back(std::make_pair(add_start, line_no));
                add_start = -1;
            }
        } else if (e.op == '+') {
            run_add++;
            nb++;
            map_a.push_back(-1);
            map_b.push_back(nb);
            a_text += '\n';
            b_text += e.line;
            b_text += '\n';
            if (add_start < 0) add_start = line_no;
            if (del_start >= 0) {
                del_ranges.push_back(std::make_pair(del_start, line_no));
                del_start = -1;
            }
        } else {
            flush_change_run();
            stats_unchanged++;
            na++;
            nb++;
            map_a.push_back(na);
            map_b.push_back(nb);
            a_text += e.line;
            a_text += '\n';
            b_text += e.line;
            b_text += '\n';
            if (del_start >= 0) {
                del_ranges.push_back(std::make_pair(del_start, line_no));
                del_start = -1;
            }
            if (add_start >= 0) {
                add_ranges.push_back(std::make_pair(add_start, line_no));
                add_start = -1;
            }
        }
        line_no++;
    }
    flush_change_run();
    if (del_start >= 0) del_ranges.push_back(std::make_pair(del_start, line_no));
    if (add_start >= 0) add_ranges.push_back(std::make_pair(add_start, line_no));
    long long stats_lines_a = stats_unchanged + stats_modified + stats_deleted;
    long long stats_lines_b = stats_unchanged + stats_modified + stats_added;
    long long stats_total = stats_lines_a + stats_lines_b;
    int stats_similarity_tenths = 1000;
    if (stats_total > 0) {
        stats_similarity_tenths = (int)((2000LL * stats_unchanged + stats_total / 2) / stats_total);
    }

    std::string out;
    out.reserve(a_text.size() + b_text.size() + entries.size() * 12 + 256);
    out += "{\"a_text\":\"";
    out += np_json_escape(a_text);
    out += "\",\"b_text\":\"";
    out += np_json_escape(b_text);
    out += "\",\"map_a\":[";
    for (size_t i = 0; i < map_a.size(); i++) {
        if (i) out += ',';
        if (map_a[i] < 0) out += "null";
        else out += std::to_string(map_a[i]);
    }
    out += "],\"map_b\":[";
    for (size_t i = 0; i < map_b.size(); i++) {
        if (i) out += ',';
        if (map_b[i] < 0) out += "null";
        else out += std::to_string(map_b[i]);
    }
    out += "],\"del_ranges\":[";
    for (size_t i = 0; i < del_ranges.size(); i++) {
        if (i) out += ',';
        out += "[" + std::to_string(del_ranges[i].first) + "," +
               std::to_string(del_ranges[i].second) + "]";
    }
    out += "],\"add_ranges\":[";
    for (size_t i = 0; i < add_ranges.size(); i++) {
        if (i) out += ',';
        out += "[" + std::to_string(add_ranges[i].first) + "," +
               std::to_string(add_ranges[i].second) + "]";
    }
    out += "],\"stats\":{\"added\":" + std::to_string(stats_added) +
           ",\"deleted\":" + std::to_string(stats_deleted) +
           ",\"modified\":" + std::to_string(stats_modified) +
           ",\"unchanged\":" + std::to_string(stats_unchanged) +
           ",\"hunks\":" + std::to_string(stats_hunks) +
           ",\"lines_a\":" + std::to_string(stats_lines_a) +
           ",\"lines_b\":" + std::to_string(stats_lines_b) +
           ",\"similarity\":" + std::to_string(stats_similarity_tenths / 10) + "." +
           std::to_string(stats_similarity_tenths % 10) + "}";
    out += "}";
    return dup_string(out, out_len);
}
