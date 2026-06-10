#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <inttypes.h>
#include <string.h>
#include <time.h>
#include <errno.h>

#ifdef _WIN32
#include <windows.h>
#include <direct.h>
#else
#include <sys/stat.h>
#include <sys/types.h>
#endif

#define DEFAULT_SEED 20260609ULL
#define SORT_SCALE_COUNT 7
#define KNAP_SCALE_COUNT 15
#define KNAP_CAP_COUNT 3
#define DP_MAX_OPS 120000000ULL
#define DP_MAX_CHOICE_BYTES (220ULL * 1024ULL * 1024ULL)

typedef struct {
    uint64_t state;
} RNG;

typedef struct {
    int id;
    int weight;
    int value_cents;
} Item;

typedef struct {
    int *ids;
    int count;
    int total_weight;
    int64_t total_value_cents;
    double elapsed_ms;
    uint64_t estimated_memory_bytes;
} KnapResult;

static uint64_t g_merge_comparisons = 0;
static uint64_t g_quick_comparisons = 0;
static const Item *g_sort_items = NULL;

static void rng_seed(RNG *rng, uint64_t seed) {
    rng->state = seed ? seed : DEFAULT_SEED;
}

static uint64_t rng_next_u64(RNG *rng) {
    uint64_t x = rng->state;
    x ^= x << 13;
    x ^= x >> 7;
    x ^= x << 17;
    rng->state = x;
    return x;
}

static int rng_int(RNG *rng, int low, int high) {
    uint64_t span = (uint64_t)(high - low + 1);
    return low + (int)(rng_next_u64(rng) % span);
}

static int make_dir(const char *path) {
#ifdef _WIN32
    if (_mkdir(path) == 0 || errno == EEXIST) return 0;
#else
    if (mkdir(path, 0777) == 0 || errno == EEXIST) return 0;
#endif
    fprintf(stderr, "Failed to create directory %s\n", path);
    return -1;
}

static int ensure_output_dirs(void) {
    if (make_dir("csv") != 0) return -1;
    if (make_dir("csv/items") != 0) return -1;
    if (make_dir("csv/selections") != 0) return -1;
    if (make_dir("charts") != 0) return -1;
    return 0;
}

static double now_ms(void) {
#ifdef _WIN32
    LARGE_INTEGER freq;
    LARGE_INTEGER counter;
    QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&counter);
    return (double)counter.QuadPart * 1000.0 / (double)freq.QuadPart;
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1000000.0;
#endif
}

void generate_random_array(int *a, int n, RNG *rng) {
    for (int i = 0; i < n; ++i) {
        a[i] = rng_int(rng, 0, 1000000);
    }
}

static int is_sorted(const int *a, int n) {
    for (int i = 1; i < n; ++i) {
        if (a[i - 1] > a[i]) return 0;
    }
    return 1;
}

uint64_t bubble_sort_count(int *a, int n) {
    uint64_t comparisons = 0;
    for (int i = 0; i < n - 1; ++i) {
        for (int j = 0; j < n - 1 - i; ++j) {
            ++comparisons;
            if (a[j] > a[j + 1]) {
                int t = a[j];
                a[j] = a[j + 1];
                a[j + 1] = t;
            }
        }
    }
    return comparisons;
}

static void merge_ranges(int *a, int *tmp, int left, int mid, int right) {
    int i = left;
    int j = mid + 1;
    int k = left;

    while (i <= mid && j <= right) {
        ++g_merge_comparisons;
        if (a[i] <= a[j]) {
            tmp[k++] = a[i++];
        } else {
            tmp[k++] = a[j++];
        }
    }
    while (i <= mid) tmp[k++] = a[i++];
    while (j <= right) tmp[k++] = a[j++];
    for (i = left; i <= right; ++i) a[i] = tmp[i];
}

static void merge_sort_recursive(int *a, int *tmp, int left, int right,
                                 FILE *rec_file, int n_label, uint64_t *call_index) {
    int size = right - left + 1;
    if (rec_file != NULL) {
        fprintf(rec_file, "%d,%" PRIu64 ",%d\n", n_label, (*call_index)++, size);
    }
    if (left >= right) return;

    int mid = left + (right - left) / 2;
    merge_sort_recursive(a, tmp, left, mid, rec_file, n_label, call_index);
    merge_sort_recursive(a, tmp, mid + 1, right, rec_file, n_label, call_index);
    merge_ranges(a, tmp, left, mid, right);
}

uint64_t merge_sort_count(int *a, int n, FILE *rec_file, int n_label) {
    int *tmp = (int *)malloc((size_t)n * sizeof(int));
    uint64_t call_index = 1;
    if (tmp == NULL) {
        fprintf(stderr, "merge_sort_count: memory allocation failed for n=%d\n", n);
        exit(1);
    }
    g_merge_comparisons = 0;
    if (n > 0) {
        merge_sort_recursive(a, tmp, 0, n - 1, rec_file, n_label, &call_index);
    }
    free(tmp);
    return g_merge_comparisons;
}

static void swap_int(int *a, int *b) {
    int t = *a;
    *a = *b;
    *b = t;
}

static int quick_partition(int *a, int low, int high) {
    int pivot = a[high];
    int i = low - 1;
    for (int j = low; j < high; ++j) {
        ++g_quick_comparisons;
        if (a[j] <= pivot) {
            ++i;
            swap_int(&a[i], &a[j]);
        }
    }
    swap_int(&a[i + 1], &a[high]);
    return i + 1;
}

static void quick_sort_recursive(int *a, int low, int high,
                                 FILE *rec_file, int n_label, uint64_t *call_index) {
    if (low > high) return;
    int size = high - low + 1;
    if (rec_file != NULL) {
        fprintf(rec_file, "%d,%" PRIu64 ",%d\n", n_label, (*call_index)++, size);
    }
    if (low >= high) return;

    int p = quick_partition(a, low, high);
    quick_sort_recursive(a, low, p - 1, rec_file, n_label, call_index);
    quick_sort_recursive(a, p + 1, high, rec_file, n_label, call_index);
}

uint64_t quick_sort_count(int *a, int n, FILE *rec_file, int n_label) {
    uint64_t call_index = 1;
    g_quick_comparisons = 0;
    if (n > 0) {
        quick_sort_recursive(a, 0, n - 1, rec_file, n_label, &call_index);
    }
    return g_quick_comparisons;
}

static void save_array_csv(const char *path, const int *a, int n) {
    FILE *f = fopen(path, "w");
    if (f == NULL) {
        fprintf(stderr, "Cannot write %s\n", path);
        exit(1);
    }
    fprintf(f, "index,value\n");
    for (int i = 0; i < n; ++i) {
        fprintf(f, "%d,%d\n", i + 1, a[i]);
    }
    fclose(f);
}

static void run_sorting_experiments(uint64_t seed) {
    const int scales[SORT_SCALE_COUNT] = {10, 100, 1000, 2000, 5000, 10000, 100000};
    RNG rng;
    rng_seed(&rng, seed ^ 0xA11CEULL);

    FILE *counts = fopen("csv/sorting_counts.csv", "w");
    FILE *n100 = fopen("csv/sorting_n100_trials.csv", "w");
    FILE *merge_rec = fopen("csv/merge_recursion_sizes.csv", "w");
    FILE *quick_rec = fopen("csv/quick_recursion_sizes.csv", "w");
    if (!counts || !n100 || !merge_rec || !quick_rec) {
        fprintf(stderr, "Cannot create sorting CSV files\n");
        exit(1);
    }

    fprintf(counts, "n,bubble_comparisons,bubble_mode,bubble_time_ms,merge_comparisons,merge_time_ms,quick_comparisons,quick_time_ms\n");
    fprintf(n100, "trial,dataset_file,bubble_comparisons,merge_comparisons,quick_comparisons\n");
    fprintf(merge_rec, "n,call_index,subproblem_size\n");
    fprintf(quick_rec, "n,call_index,subproblem_size\n");

    for (int trial = 1; trial <= 2; ++trial) {
        int n = 100;
        int *base = (int *)malloc((size_t)n * sizeof(int));
        int *work = (int *)malloc((size_t)n * sizeof(int));
        if (!base || !work) exit(1);
        generate_random_array(base, n, &rng);
        char dataset_path[128];
        snprintf(dataset_path, sizeof(dataset_path), "csv/sorting_n100_dataset_%d.csv", trial);
        save_array_csv(dataset_path, base, n);

        memcpy(work, base, (size_t)n * sizeof(int));
        uint64_t bubble = bubble_sort_count(work, n);
        memcpy(work, base, (size_t)n * sizeof(int));
        uint64_t merge = merge_sort_count(work, n, NULL, n);
        memcpy(work, base, (size_t)n * sizeof(int));
        uint64_t quick = quick_sort_count(work, n, NULL, n);
        fprintf(n100, "%d,%s,%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                trial, dataset_path, bubble, merge, quick);
        free(work);
        free(base);
    }

    for (int s = 0; s < SORT_SCALE_COUNT; ++s) {
        int n = scales[s];
        int *base = (int *)malloc((size_t)n * sizeof(int));
        int *work = (int *)malloc((size_t)n * sizeof(int));
        if (!base || !work) {
            fprintf(stderr, "Sorting allocation failed for n=%d\n", n);
            exit(1);
        }
        generate_random_array(base, n, &rng);

        uint64_t bubble = (uint64_t)n * (uint64_t)(n - 1) / 2ULL;
        double bubble_time = 0.0;
        const char *bubble_mode = "executed";
        if (n <= 10000) {
            memcpy(work, base, (size_t)n * sizeof(int));
            double t0 = now_ms();
            bubble = bubble_sort_count(work, n);
            bubble_time = now_ms() - t0;
            if (!is_sorted(work, n)) fprintf(stderr, "Bubble sort failed for n=%d\n", n);
        } else {
            bubble_mode = "analytical_count";
        }

        memcpy(work, base, (size_t)n * sizeof(int));
        double t0 = now_ms();
        uint64_t merge = merge_sort_count(work, n, merge_rec, n);
        double merge_time = now_ms() - t0;
        if (!is_sorted(work, n)) fprintf(stderr, "Merge sort failed for n=%d\n", n);

        memcpy(work, base, (size_t)n * sizeof(int));
        t0 = now_ms();
        uint64_t quick = quick_sort_count(work, n, quick_rec, n);
        double quick_time = now_ms() - t0;
        if (!is_sorted(work, n)) fprintf(stderr, "Quick sort failed for n=%d\n", n);

        fprintf(counts, "%d,%" PRIu64 ",%s,%.3f,%" PRIu64 ",%.3f,%" PRIu64 ",%.3f\n",
                n, bubble, bubble_mode, bubble_time, merge, merge_time, quick, quick_time);

        free(work);
        free(base);
    }

    fclose(quick_rec);
    fclose(merge_rec);
    fclose(n100);
    fclose(counts);
}

void generate_knapsack_items(Item *items, int n, RNG *rng) {
    for (int i = 0; i < n; ++i) {
        items[i].id = i + 1;
        items[i].weight = rng_int(rng, 1, 100);
        items[i].value_cents = rng_int(rng, 10000, 100000);
    }
}

static void save_items_csv(const char *path, const Item *items, int n) {
    FILE *f = fopen(path, "w");
    if (f == NULL) {
        fprintf(stderr, "Cannot write %s\n", path);
        exit(1);
    }
    fprintf(f, "item_id,weight,value\n");
    for (int i = 0; i < n; ++i) {
        fprintf(f, "%d,%d,%.2f\n", items[i].id, items[i].weight, items[i].value_cents / 100.0);
    }
    fclose(f);
}

static void free_knap_result(KnapResult *r) {
    free(r->ids);
    r->ids = NULL;
    r->count = 0;
}

static int compare_int_asc(const void *a, const void *b) {
    int ia = *(const int *)a;
    int ib = *(const int *)b;
    return (ia > ib) - (ia < ib);
}

static void finish_result_from_ids(KnapResult *r, const Item *items, int n) {
    r->total_weight = 0;
    r->total_value_cents = 0;
    for (int i = 0; i < r->count; ++i) {
        int id = r->ids[i];
        if (id < 1 || id > n) continue;
        r->total_weight += items[id - 1].weight;
        r->total_value_cents += items[id - 1].value_cents;
    }
    qsort(r->ids, (size_t)r->count, sizeof(int), compare_int_asc);
}

static void write_selection_csv(const char *path, const Item *items, int n, const KnapResult *r) {
    FILE *f = fopen(path, "w");
    if (f == NULL) {
        fprintf(stderr, "Cannot write %s\n", path);
        exit(1);
    }
    fprintf(f, "item_id,weight,value\n");
    for (int i = 0; i < r->count; ++i) {
        int id = r->ids[i];
        if (id >= 1 && id <= n) {
            fprintf(f, "%d,%d,%.2f\n", id, items[id - 1].weight, items[id - 1].value_cents / 100.0);
        }
    }
    fclose(f);
}

static void selected_ids_to_string(const KnapResult *r, char *buf, size_t buf_size) {
    size_t pos = 0;
    if (buf_size == 0) return;
    buf[0] = '\0';
    for (int i = 0; i < r->count; ++i) {
        int written = snprintf(buf + pos, buf_size - pos, "%s%d", i ? " " : "", r->ids[i]);
        if (written < 0) break;
        if ((size_t)written >= buf_size - pos) {
            buf[buf_size - 1] = '\0';
            break;
        }
        pos += (size_t)written;
    }
}

KnapResult knapsack_bruteforce(const Item *items, int n, int capacity) {
    KnapResult r;
    memset(&r, 0, sizeof(r));
    r.ids = (int *)malloc((size_t)n * sizeof(int));
    int *current = (int *)malloc((size_t)n * sizeof(int));
    if (!r.ids || !current) exit(1);
    r.estimated_memory_bytes = (uint64_t)n * sizeof(Item) + 2ULL * (uint64_t)n * sizeof(int);

    double t0 = now_ms();
    uint64_t subsets = 1ULL << n;
    for (uint64_t mask = 0; mask < subsets; ++mask) {
        int weight = 0;
        int64_t value = 0;
        int count = 0;
        for (int i = 0; i < n; ++i) {
            if (mask & (1ULL << i)) {
                weight += items[i].weight;
                if (weight > capacity) break;
                value += items[i].value_cents;
                current[count++] = items[i].id;
            }
        }
        if (weight <= capacity && value > r.total_value_cents) {
            r.total_value_cents = value;
            r.total_weight = weight;
            r.count = count;
            memcpy(r.ids, current, (size_t)count * sizeof(int));
        }
    }
    r.elapsed_ms = now_ms() - t0;
    qsort(r.ids, (size_t)r.count, sizeof(int), compare_int_asc);
    free(current);
    return r;
}

typedef struct {
    const Item *items;
    int n;
    int capacity;
    int *current;
    int current_count;
    int *best;
    int best_count;
    int best_weight;
    int64_t best_value;
    int64_t *suffix_value;
} BacktrackState;

static void backtrack_dfs(BacktrackState *st, int idx, int weight, int64_t value) {
    if (idx == st->n) {
        if (value > st->best_value) {
            st->best_value = value;
            st->best_weight = weight;
            st->best_count = st->current_count;
            memcpy(st->best, st->current, (size_t)st->best_count * sizeof(int));
        }
        return;
    }

    if (value + st->suffix_value[idx] <= st->best_value) return;

    if (weight + st->items[idx].weight <= st->capacity) {
        st->current[st->current_count++] = st->items[idx].id;
        backtrack_dfs(st, idx + 1, weight + st->items[idx].weight,
                      value + st->items[idx].value_cents);
        --st->current_count;
    }
    backtrack_dfs(st, idx + 1, weight, value);
}

KnapResult knapsack_backtracking(const Item *items, int n, int capacity) {
    KnapResult r;
    memset(&r, 0, sizeof(r));

    BacktrackState st;
    memset(&st, 0, sizeof(st));
    st.items = items;
    st.n = n;
    st.capacity = capacity;
    st.current = (int *)malloc((size_t)n * sizeof(int));
    st.best = (int *)malloc((size_t)n * sizeof(int));
    st.suffix_value = (int64_t *)calloc((size_t)n + 1, sizeof(int64_t));
    if (!st.current || !st.best || !st.suffix_value) exit(1);

    for (int i = n - 1; i >= 0; --i) {
        st.suffix_value[i] = st.suffix_value[i + 1] + items[i].value_cents;
    }

    double t0 = now_ms();
    backtrack_dfs(&st, 0, 0, 0);
    r.elapsed_ms = now_ms() - t0;

    r.ids = (int *)malloc((size_t)st.best_count * sizeof(int));
    if (st.best_count > 0 && !r.ids) exit(1);
    memcpy(r.ids, st.best, (size_t)st.best_count * sizeof(int));
    r.count = st.best_count;
    r.total_weight = st.best_weight;
    r.total_value_cents = st.best_value;
    r.estimated_memory_bytes = (uint64_t)n * sizeof(Item) + 2ULL * (uint64_t)n * sizeof(int)
                              + ((uint64_t)n + 1ULL) * sizeof(int64_t);
    qsort(r.ids, (size_t)r.count, sizeof(int), compare_int_asc);

    free(st.suffix_value);
    free(st.best);
    free(st.current);
    return r;
}

static int compare_ratio_desc(const void *a, const void *b) {
    int ia = *(const int *)a;
    int ib = *(const int *)b;
    const Item *x = &g_sort_items[ia];
    const Item *y = &g_sort_items[ib];
    double rx = (double)x->value_cents / (double)x->weight;
    double ry = (double)y->value_cents / (double)y->weight;
    if (rx < ry) return 1;
    if (rx > ry) return -1;
    return (x->id > y->id) - (x->id < y->id);
}

KnapResult knapsack_greedy(const Item *items, int n, int capacity) {
    KnapResult r;
    memset(&r, 0, sizeof(r));
    int *idx = (int *)malloc((size_t)n * sizeof(int));
    r.ids = (int *)malloc((size_t)n * sizeof(int));
    if (!idx || !r.ids) exit(1);
    r.estimated_memory_bytes = (uint64_t)n * sizeof(Item) + 2ULL * (uint64_t)n * sizeof(int);

    double t0 = now_ms();
    for (int i = 0; i < n; ++i) idx[i] = i;
    g_sort_items = items;
    qsort(idx, (size_t)n, sizeof(int), compare_ratio_desc);
    g_sort_items = NULL;

    for (int k = 0; k < n; ++k) {
        const Item *it = &items[idx[k]];
        if (r.total_weight + it->weight <= capacity) {
            r.ids[r.count++] = it->id;
            r.total_weight += it->weight;
            r.total_value_cents += it->value_cents;
        }
    }
    r.elapsed_ms = now_ms() - t0;
    qsort(r.ids, (size_t)r.count, sizeof(int), compare_int_asc);
    free(idx);
    return r;
}

static void bitset_set(unsigned char *bits, uint64_t index) {
    bits[index >> 3] |= (unsigned char)(1U << (index & 7U));
}

static int bitset_get(const unsigned char *bits, uint64_t index) {
    return (bits[index >> 3] >> (index & 7U)) & 1U;
}

KnapResult knapsack_dp_1d(const Item *items, int n, int capacity) {
    KnapResult r;
    memset(&r, 0, sizeof(r));
    int64_t *dp = (int64_t *)calloc((size_t)capacity + 1, sizeof(int64_t));
    uint64_t bit_count = (uint64_t)n * (uint64_t)(capacity + 1);
    uint64_t choice_bytes = (bit_count + 7ULL) / 8ULL;
    unsigned char *choice = (unsigned char *)calloc((size_t)choice_bytes, 1);
    int *selected = (int *)malloc((size_t)n * sizeof(int));
    if (!dp || !choice || !selected) {
        fprintf(stderr, "DP allocation failed for n=%d capacity=%d\n", n, capacity);
        exit(1);
    }
    r.estimated_memory_bytes = (uint64_t)n * sizeof(Item)
                              + ((uint64_t)capacity + 1ULL) * sizeof(int64_t)
                              + choice_bytes
                              + (uint64_t)n * sizeof(int);

    double t0 = now_ms();
    for (int i = 0; i < n; ++i) {
        int w = items[i].weight;
        int v = items[i].value_cents;
        for (int c = capacity; c >= w; --c) {
            int64_t candidate = dp[c - w] + v;
            if (candidate > dp[c]) {
                dp[c] = candidate;
                bitset_set(choice, (uint64_t)i * (uint64_t)(capacity + 1) + (uint64_t)c);
            }
        }
    }

    int c = capacity;
    for (int i = n - 1; i >= 0; --i) {
        uint64_t pos = (uint64_t)i * (uint64_t)(capacity + 1) + (uint64_t)c;
        if (c >= 0 && bitset_get(choice, pos)) {
            selected[r.count++] = items[i].id;
            c -= items[i].weight;
        }
    }
    r.total_value_cents = dp[capacity];
    r.elapsed_ms = now_ms() - t0;

    r.ids = (int *)malloc((size_t)r.count * sizeof(int));
    if (r.count > 0 && !r.ids) exit(1);
    memcpy(r.ids, selected, (size_t)r.count * sizeof(int));
    finish_result_from_ids(&r, items, n);

    free(selected);
    free(choice);
    free(dp);
    return r;
}

static void write_knapsack_result_row(FILE *f, int case_index, int n, int capacity,
                                      const char *algorithm, const char *status,
                                      const KnapResult *r, const char *selection_file,
                                      const char *notes) {
    int count = r ? r->count : 0;
    int weight = r ? r->total_weight : 0;
    double value = r ? r->total_value_cents / 100.0 : 0.0;
    double elapsed = r ? r->elapsed_ms : 0.0;
    uint64_t memory = r ? r->estimated_memory_bytes : 0ULL;
    fprintf(f, "%d,%d,%d,%s,%s,%d,%d,%.2f,%.3f,%" PRIu64 ",%s,%s\n",
            case_index, n, capacity, algorithm, status, count, weight, value,
            elapsed, memory, selection_file ? selection_file : "", notes ? notes : "");
}

static void write_small_knapsack_result_row(FILE *f, int case_index, int n, int capacity,
                                            int total_weight_all, const char *algorithm,
                                            const char *status, const KnapResult *r,
                                            const char *selection_file, const char *notes) {
    char ids[2048];
    selected_ids_to_string(r, ids, sizeof(ids));
    fprintf(f, "%d,%d,%d,%d,%s,%s,\"%s\",%d,%d,%.2f,%.3f,%" PRIu64 ",%s,%s\n",
            case_index, n, capacity, total_weight_all, algorithm, status, ids,
            r->count, r->total_weight, r->total_value_cents / 100.0, r->elapsed_ms,
            r->estimated_memory_bytes, selection_file ? selection_file : "", notes ? notes : "");
}

static void run_validation(FILE *results) {
    Item sample[5] = {
        {1, 2, 600},
        {2, 2, 300},
        {3, 6, 500},
        {4, 5, 400},
        {5, 4, 600}
    };
    const int n = 5;
    const int capacity = 10;

    FILE *v = fopen("csv/knapsack_validation.csv", "w");
    if (!v) exit(1);
    fprintf(v, "algorithm,selected_ids,total_weight,total_value,execution_time_ms,passed\n");

    KnapResult brute = knapsack_bruteforce(sample, n, capacity);
    KnapResult dp = knapsack_dp_1d(sample, n, capacity);
    KnapResult greedy = knapsack_greedy(sample, n, capacity);
    KnapResult back = knapsack_backtracking(sample, n, capacity);
    KnapResult arr[4] = {brute, dp, greedy, back};
    const char *names[4] = {"bruteforce", "dynamic_programming", "greedy", "backtracking"};

    for (int k = 0; k < 4; ++k) {
        fprintf(v, "%s,\"", names[k]);
        for (int i = 0; i < arr[k].count; ++i) {
            fprintf(v, "%s%d", i ? " " : "", arr[k].ids[i]);
        }
        int passed = (strcmp(names[k], "greedy") == 0)
                         ? (arr[k].total_weight <= capacity)
                         : (arr[k].total_value_cents == 1500 && arr[k].total_weight == 8);
        fprintf(v, "\",%d,%.2f,%.3f,%s\n", arr[k].total_weight,
                arr[k].total_value_cents / 100.0, arr[k].elapsed_ms,
                passed ? "yes" : "no");
        write_knapsack_result_row(results, 0, n, capacity, names[k], "validation_executed",
                                  &arr[k], "", passed ? "built_in_example" : "validation_failed");
    }

    free_knap_result(&back);
    free_knap_result(&greedy);
    free_knap_result(&dp);
    free_knap_result(&brute);
    fclose(v);
}

static int dp_case_feasible(int n, int capacity, char *reason, size_t reason_size) {
    uint64_t ops = (uint64_t)n * (uint64_t)capacity;
    uint64_t bits = (uint64_t)n * (uint64_t)(capacity + 1);
    uint64_t bytes = (bits + 7ULL) / 8ULL;
    if (ops > DP_MAX_OPS) {
        snprintf(reason, reason_size, "not executed: estimated DP transitions %" PRIu64 " exceed limit %" PRIu64,
                 ops, (uint64_t)DP_MAX_OPS);
        return 0;
    }
    if (bytes > DP_MAX_CHOICE_BYTES) {
        snprintf(reason, reason_size, "not executed: reconstruction bitset %" PRIu64 " bytes exceeds memory limit %" PRIu64,
                 bytes, (uint64_t)DP_MAX_CHOICE_BYTES);
        return 0;
    }
    reason[0] = '\0';
    return 1;
}

static int total_item_weight(const Item *items, int n) {
    int total = 0;
    for (int i = 0; i < n; ++i) total += items[i].weight;
    return total;
}

static void run_small_knapsack_experiments(uint64_t seed) {
    const int small_counts[5] = {5, 10, 15, 20, 25};
    const char *names[4] = {"bruteforce", "dynamic_programming", "greedy", "backtracking"};

    FILE *small = fopen("csv/small_knapsack_results.csv", "w");
    if (!small) {
        fprintf(stderr, "Cannot create small_knapsack_results.csv\n");
        exit(1);
    }
    fprintf(small, "case_index,n,capacity,total_weight_all,algorithm,status,selected_ids,selected_count,total_weight,total_value,execution_time_ms,estimated_memory_bytes,selection_file,notes\n");

    for (int case_idx = 0; case_idx < 5; ++case_idx) {
        int n = small_counts[case_idx];
        RNG rng;
        rng_seed(&rng, seed ^ (0x515A0000ULL + (uint64_t)(case_idx + 1) * 8191ULL));
        Item *items = (Item *)malloc((size_t)n * sizeof(Item));
        if (!items) exit(1);
        generate_knapsack_items(items, n, &rng);
        int total_w = total_item_weight(items, n);
        int capacity = (int)(0.3 * (double)total_w + 0.5);
        if (capacity < 1) capacity = 1;

        char item_path[160];
        snprintf(item_path, sizeof(item_path), "csv/items/small_knapsack_items_n%d.csv", n);
        save_items_csv(item_path, items, n);

        KnapResult results[4];
        results[0] = knapsack_bruteforce(items, n, capacity);
        results[1] = knapsack_dp_1d(items, n, capacity);
        results[2] = knapsack_greedy(items, n, capacity);
        results[3] = knapsack_backtracking(items, n, capacity);

        for (int k = 0; k < 4; ++k) {
            char sel_path[180];
            snprintf(sel_path, sizeof(sel_path),
                     "csv/selections/small_%s_n%d_C%d.csv", names[k], n, capacity);
            write_selection_csv(sel_path, items, n, &results[k]);
            write_small_knapsack_result_row(small, case_idx + 1, n, capacity, total_w,
                                            names[k], "executed", &results[k], sel_path,
                                            "small-scale full execution");
        }

        for (int k = 3; k >= 0; --k) free_knap_result(&results[k]);
        free(items);
    }

    fclose(small);
}

static void run_knapsack_experiments(uint64_t seed) {
    const int item_counts[KNAP_SCALE_COUNT] = {
        1000, 2000, 3000, 40000, 5000, 6000, 7000, 8000,
        9000, 10000, 20000, 40000, 80000, 160000, 320000
    };
    const int capacities[KNAP_CAP_COUNT] = {10000, 100000, 1000000};

    FILE *results = fopen("csv/knapsack_results.csv", "w");
    if (!results) {
        fprintf(stderr, "Cannot create knapsack_results.csv\n");
        exit(1);
    }
    fprintf(results, "case_index,n,capacity,algorithm,status,selected_count,total_weight,total_value,execution_time_ms,estimated_memory_bytes,selection_file,notes\n");
    run_validation(results);
    run_small_knapsack_experiments(seed);

    for (int case_idx = 0; case_idx < KNAP_SCALE_COUNT; ++case_idx) {
        int n = item_counts[case_idx];
        RNG rng;
        rng_seed(&rng, seed ^ (0xBEEF0000ULL + (uint64_t)(case_idx + 1) * 104729ULL));
        Item *items = (Item *)malloc((size_t)n * sizeof(Item));
        if (!items) {
            fprintf(stderr, "Item allocation failed for n=%d\n", n);
            exit(1);
        }
        generate_knapsack_items(items, n, &rng);

        char item_path[160];
        if (n == 1000 && case_idx == 0) {
            snprintf(item_path, sizeof(item_path), "csv/items/knapsack_items_1000.csv");
        } else {
            snprintf(item_path, sizeof(item_path), "csv/items/knapsack_items_case%02d_n%d.csv", case_idx + 1, n);
        }
        save_items_csv(item_path, items, n);

        for (int cidx = 0; cidx < KNAP_CAP_COUNT; ++cidx) {
            int capacity = capacities[cidx];

            KnapResult empty;
            memset(&empty, 0, sizeof(empty));
            write_knapsack_result_row(results, case_idx + 1, n, capacity, "bruteforce",
                                      "not_executed", &empty, "",
                                      "not executed due to exponential complexity for n >= 1000");
            write_knapsack_result_row(results, case_idx + 1, n, capacity, "backtracking",
                                      "not_executed", &empty, "",
                                      "not executed due to exponential complexity for n >= 1000");

            char note[180];
            if (dp_case_feasible(n, capacity, note, sizeof(note))) {
                KnapResult dp = knapsack_dp_1d(items, n, capacity);
                char sel_path[180];
                snprintf(sel_path, sizeof(sel_path),
                         "csv/selections/dp_case%02d_n%d_C%d.csv", case_idx + 1, n, capacity);
                write_selection_csv(sel_path, items, n, &dp);
                write_knapsack_result_row(results, case_idx + 1, n, capacity,
                                          "dynamic_programming", "executed", &dp, sel_path,
                                          "1D DP with bitset reconstruction");
                free_knap_result(&dp);
            } else {
                KnapResult empty_dp;
                memset(&empty_dp, 0, sizeof(empty_dp));
                uint64_t choice_bytes = (((uint64_t)n * (uint64_t)(capacity + 1)) + 7ULL) / 8ULL;
                empty_dp.estimated_memory_bytes = (uint64_t)n * sizeof(Item)
                                                + ((uint64_t)capacity + 1ULL) * sizeof(int64_t)
                                                + choice_bytes;
                write_knapsack_result_row(results, case_idx + 1, n, capacity,
                                          "dynamic_programming", "not_executed",
                                          &empty_dp, "", note);
            }

            KnapResult greedy = knapsack_greedy(items, n, capacity);
            char sel_path[180];
            snprintf(sel_path, sizeof(sel_path),
                     "csv/selections/greedy_case%02d_n%d_C%d.csv", case_idx + 1, n, capacity);
            write_selection_csv(sel_path, items, n, &greedy);
            write_knapsack_result_row(results, case_idx + 1, n, capacity,
                                      "greedy", "executed", &greedy, sel_path,
                                      "value-density heuristic; not guaranteed optimal");
            free_knap_result(&greedy);
        }
        free(items);
    }

    fclose(results);
}

int main(int argc, char **argv) {
    uint64_t seed = DEFAULT_SEED;
    if (argc >= 2) {
        seed = strtoull(argv[1], NULL, 10);
    }

    if (ensure_output_dirs() != 0) return 1;

    double start = now_ms();
    run_sorting_experiments(seed);
    run_knapsack_experiments(seed);
    double elapsed = now_ms() - start;

    FILE *meta = fopen("csv/experiment_metadata.csv", "w");
    if (meta) {
        fprintf(meta, "key,value\n");
        fprintf(meta, "random_seed,%" PRIu64 "\n", seed);
        fprintf(meta, "timing_method,high_resolution_monotonic_clock_ms\n");
        fprintf(meta, "dp_transition_limit,%" PRIu64 "\n", (uint64_t)DP_MAX_OPS);
        fprintf(meta, "dp_choice_memory_limit_bytes,%" PRIu64 "\n", (uint64_t)DP_MAX_CHOICE_BYTES);
        fprintf(meta, "total_generation_and_experiment_time_ms,%.3f\n", elapsed);
        fclose(meta);
    }

    printf("Algorithm analysis experiments completed in %.3f ms with seed %" PRIu64 ".\n", elapsed, seed);
    printf("CSV outputs are under csv/; chart and report artifacts can be generated with scripts/generate_artifacts.py.\n");
    return 0;
}
