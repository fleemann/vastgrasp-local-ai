/* Built on the target Mac. No Python code runs between fork and exec in a threaded process. */
#include <errno.h>
#include <inttypes.h>
#include <libproc.h>
#include <limits.h>
#include <mach/mach.h>
#include <mach-o/dyld.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/event.h>
#include <sys/resource.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>

static bool cpu_ticks(host_t host, uint64_t ticks[CPU_STATE_MAX]) {
    natural_t cpus;
    processor_info_array_t data;
    mach_msg_type_number_t count;
    if (host_processor_info(host, PROCESSOR_CPU_LOAD_INFO, &cpus, &data, &count) != KERN_SUCCESS)
        return false;
    bool valid = cpus && count == cpus * CPU_STATE_MAX;
    if (valid) {
        for (mach_msg_type_number_t i = 0; i < count; ++i)
            ticks[i % CPU_STATE_MAX] += (natural_t)data[i];
    }
    vm_deallocate(mach_task_self(), (vm_address_t)data, count * sizeof(*data));
    return valid;
}

static int snapshot(void) {
    host_t host = mach_host_self();
    uint64_t first[CPU_STATE_MAX] = {0}, last[CPU_STATE_MAX] = {0};
    if (!cpu_ticks(host, first) || usleep(200000) || !cpu_ticks(host, last))
        return 1;
    uint64_t total = 0;
    for (int i = 0; i < CPU_STATE_MAX; ++i) {
        if (last[i] < first[i]) return 1; /* A counter wrapped or CPU topology changed. */
        total += last[i] - first[i];
    }
    vm_statistics64_data_t vm;
    mach_msg_type_number_t words = HOST_VM_INFO64_COUNT;
    vm_size_t page;
    uint32_t pressure;
    size_t len = sizeof(pressure);
    if (!total || host_page_size(host, &page) != KERN_SUCCESS ||
        host_statistics64(host, HOST_VM_INFO64, (host_info64_t)&vm, &words) != KERN_SUCCESS ||
        words < HOST_VM_INFO64_REV1_COUNT ||
        sysctlbyname("kern.memorystatus_vm_pressure_level", &pressure, &len, NULL, 0) ||
        len != sizeof(pressure) || (pressure != 1 && pressure != 2 && pressure != 4))
        return 1;
    uint64_t file_pages = vm.external_page_count > vm.speculative_count ?
                          vm.external_page_count - vm.speculative_count : 0;
    uint64_t available = page * ((uint64_t)vm.free_count +
                                (file_pages < vm.inactive_count ? file_pages : vm.inactive_count));
    double busy = 100.0 * (total - (last[CPU_STATE_IDLE] - first[CPU_STATE_IDLE])) / total;
    printf("%" PRIu64 " %.3f %d\n", available, busy, pressure == 1 ? 0 : 100);
    return 0;
}

static void stop_group(void) {
    /* The guard stays in this private group, so its ID cannot be recycled under it. */
    kill(0, SIGKILL);
    _exit(1);
}

static void guard(pid_t owner, pid_t encoder, int ready, bool half_cpu) {
    close(STDIN_FILENO);
    close(STDOUT_FILENO);
    close(STDERR_FILENO);
    int queue = kqueue();
    struct kevent changes[2];
    EV_SET(&changes[0], owner, EVFILT_PROC, EV_ADD, NOTE_EXIT, 0, NULL);
    EV_SET(&changes[1], encoder, EVFILT_PROC, EV_ADD, NOTE_EXIT, 0, NULL);
    if (queue < 0 || kevent(queue, changes, 2, NULL, 0, NULL) < 0 ||
        getppid() != encoder || write(ready, "1", 1) != 1)
        stop_group();
    close(ready);
    uint64_t started = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    bool running = true;
    for (;;) {
        struct kevent event;
        /* On one vCPU leave ~50% headroom within each 200 ms admission sample.
           Only FFmpeg is paused. Parent death is observed even during a stopped slice. */
        struct timespec interval = {0, half_cpu ? 25000000 : 200000000};
        int n = kevent(queue, NULL, 0, &event, 1, &interval);
        if (n < 0 && errno == EINTR) continue;
        if (n == 1 && event.ident == (uintptr_t)encoder && !(event.flags & EV_ERROR))
            _exit(0);
        if (n != 0 || clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - started > 90000000000ULL)
            stop_group();
        struct proc_taskinfo info;
        if (proc_pidinfo(encoder, PROC_PIDTASKINFO, 0, &info, sizeof(info)) != sizeof(info) ||
            info.pti_resident_size > 768ULL * 1024 * 1024)
            stop_group();
        if (half_cpu) {
            if (kill(encoder, running ? SIGSTOP : SIGCONT)) stop_group();
            running = !running;
        }
    }
}

static bool limit(int type, rlim_t cap) {
    struct rlimit r;
    if (getrlimit(type, &r)) return false;
    if (r.rlim_cur < cap) cap = r.rlim_cur;
    r.rlim_cur = r.rlim_max = cap;
    return setrlimit(type, &r) == 0;
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--snapshot")) return snapshot();
    pid_t self = getpid(), owner = getppid();
    char *end;
    if (argc < 5 || (strcmp(argv[2], "50") && strcmp(argv[2], "100")) || owner <= 1 || getpgrp() != self || getsid(0) != self ||
        strtol(argv[1], &end, 10) != owner || *end)
        return 1;
    char exe[PATH_MAX], resolved[PATH_MAX];
    uint32_t size = sizeof(exe);
    if (_NSGetExecutablePath(exe, &size) || !realpath(exe, resolved)) return 1;
    char *base = strrchr(resolved, '/');
    if (!base || strlcpy(base + 1, "ffmpeg", sizeof(resolved) - (base + 1 - resolved)) >=
                  sizeof(resolved) - (base + 1 - resolved) || strcmp(argv[3], resolved))
        return 1;
    long cpus = sysconf(_SC_NPROCESSORS_ONLN);
    if (cpus < 1) return 1;
    bool half_cpu = cpus == 1 || !strcmp(argv[2], "50");
    int sync[2];
    if (pipe(sync)) return 1;
    pid_t watcher = fork();
    if (watcher < 0) return 1;
    if (!watcher) {
        close(sync[0]);
        guard(owner, self, sync[1], half_cpu);
        _exit(1);
    }
    close(sync[1]);
    char ok;
    if (read(sync[0], &ok, 1) != 1 || ok != '1' || getppid() != owner) return 1;
    close(sync[0]);
    if (!limit(RLIMIT_CPU, 60) || !limit(RLIMIT_FSIZE, 16 * 1024 * 1024) ||
        !limit(RLIMIT_CORE, 0) || setpriority(PRIO_PROCESS, 0, 10))
        return 1;
    execv(resolved, argv + 3);
    return 1;
}
