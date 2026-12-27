/* Brash job control: the one C file every shell process and terminal call goes
 * through. Signals follow the interactive-shell convention: ignore QUIT, TSTP,
 * TTIN and TTOU in the shell, remember INT in a flag, and put every foreground
 * job in its own process group that owns the terminal before `exec`.
 *
 * Every function returns 0 or a positive value on success and -errno on failure.
 * Spawned children are direct children of the caller; `wait` reaps them.
 */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

extern char **environ;

static volatile sig_atomic_t brash_int_flag = 0;
static volatile sig_atomic_t brash_winch_flag = 0;

static void brash_int_handler(int sig) {
    (void)sig;
    brash_int_flag = 1;
}

static void brash_winch_handler(int sig) {
    (void)sig;
    brash_winch_flag = 1;
}

/* Parse a NUL-separated list into a NULL-terminated vector. The buffer must
 * end in NUL and every entry must be non-empty. Caller frees the vector, not
 * the strings, which point into `buf`. */
static int brash_parse_list(const uint8_t *buf, uint64_t len, char ***out, size_t *out_n) {
    *out = NULL;
    *out_n = 0;
    if (len == 0) return 0;
    if (buf == NULL || buf[len - 1] != 0) return EINVAL;
    size_t n = 0;
    for (uint64_t i = 0; i < len; ++i) {
        if (buf[i] == 0) {
            if (n == SIZE_MAX - 1) return ENOMEM;
            ++n;
        }
    }
    char **vec = (char **)calloc(n + 1, sizeof(char *));
    if (vec == NULL) return ENOMEM;
    size_t idx = 0;
    uint64_t start = 0;
    for (uint64_t i = 0; i < len; ++i) {
        if (buf[i] == 0) {
            if (i == start) {
                free(vec);
                return EINVAL;
            }
            vec[idx++] = (char *)(uintptr_t)(buf + start);
            start = i + 1;
        }
    }
    *out = vec;
    *out_n = n;
    return 0;
}

int32_t brash_job_init(int32_t tty) {
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = SIG_IGN;
    if (sigemptyset(&sa.sa_mask) != 0) return -errno;
    if (sigaction(SIGQUIT, &sa, NULL) != 0) return -errno;
    if (sigaction(SIGTSTP, &sa, NULL) != 0) return -errno;
    if (sigaction(SIGTTIN, &sa, NULL) != 0) return -errno;
    if (sigaction(SIGTTOU, &sa, NULL) != 0) return -errno;

    sa.sa_handler = brash_int_handler;
    sa.sa_flags = 0;
    if (sigaction(SIGINT, &sa, NULL) != 0) return -errno;

    sa.sa_handler = brash_winch_handler;
    sa.sa_flags = 0;
    if (sigaction(SIGWINCH, &sa, NULL) != 0) return -errno;

    /* A session leader already owns its group; anything else joins itself. */
    if (getpgrp() != getpid()) {
        if (setpgid(0, 0) != 0) return -errno;
    }
    if (tty >= 0) {
        if (tcsetpgrp(tty, getpgrp()) != 0) return -errno;
    }
    return 0;
}

int32_t brash_job_interrupted(void) {
    int32_t was = brash_int_flag ? 1 : 0;
    brash_int_flag = 0;
    return was;
}

int32_t brash_job_spawn(const uint8_t *argv, uint64_t argv_len,
                        const uint8_t *env, uint64_t env_len,
                        const int32_t *fd_pairs, uint64_t pairs,
                        int32_t pgid, int32_t tty) {
    char **argv_vec = NULL;
    size_t argv_n = 0;
    char **env_vec = NULL;
    size_t env_n = 0;
    int err = brash_parse_list(argv, argv_len, &argv_vec, &argv_n);
    if (err != 0) return -err;
    if (argv_n == 0) {
        free(argv_vec);
        return -EINVAL;
    }
    if (env_len != 0) {
        err = brash_parse_list(env, env_len, &env_vec, &env_n);
        if (err != 0) {
            free(argv_vec);
            return -err;
        }
    }

    posix_spawn_file_actions_t actions;
    posix_spawnattr_t attrs;
    err = posix_spawn_file_actions_init(&actions);
    if (err != 0) goto done;
    err = posix_spawnattr_init(&attrs);
    if (err != 0) {
        posix_spawn_file_actions_destroy(&actions);
        goto done;
    }
    for (uint64_t i = 0; i < pairs; ++i) {
        int child_fd = fd_pairs[2 * i];
        int parent_fd = fd_pairs[2 * i + 1];
        if (child_fd < 0 || parent_fd < 0) {
            err = EINVAL;
            goto destroy;
        }
        err = posix_spawn_file_actions_adddup2(&actions, parent_fd, child_fd);
        if (err != 0) goto destroy;
    }
    sigset_t def;
    if (sigemptyset(&def) != 0) {
        err = errno;
        goto destroy;
    }
    sigaddset(&def, SIGINT);
    sigaddset(&def, SIGQUIT);
    sigaddset(&def, SIGTSTP);
    sigaddset(&def, SIGTTIN);
    sigaddset(&def, SIGTTOU);
    sigset_t empty_mask;
    if (sigemptyset(&empty_mask) != 0) {
        err = errno;
        goto destroy;
    }
    err = posix_spawnattr_setflags(
        &attrs, POSIX_SPAWN_SETPGROUP | POSIX_SPAWN_SETSIGDEF | POSIX_SPAWN_SETSIGMASK);
    if (err != 0) goto destroy;
    err = posix_spawnattr_setpgroup(&attrs, pgid);
    if (err != 0) goto destroy;
    err = posix_spawnattr_setsigdefault(&attrs, &def);
    if (err != 0) goto destroy;
    err = posix_spawnattr_setsigmask(&attrs, &empty_mask);
    if (err != 0) goto destroy;
    if (tty >= 0) {
        err = posix_spawn_file_actions_addtcsetpgrp_np(&actions, tty);
        if (err != 0) goto destroy;
    }

    pid_t child = -1;
    err = posix_spawnp(&child, argv_vec[0], &actions, &attrs, argv_vec,
                       env_len != 0 ? env_vec : environ);
    if (err != 0) {
        child = -1;
    }

destroy:
    posix_spawnattr_destroy(&attrs);
    posix_spawn_file_actions_destroy(&actions);
done:
    free(argv_vec);
    free(env_vec);
    if (err != 0) return -err;
    return (int32_t)child;
}

int32_t brash_job_wait(int32_t pgid, int32_t block, int32_t *kind, int32_t *value) {
    int status = 0;
    int flags = WUNTRACED | WCONTINUED;
    if (!block) flags |= WNOHANG;
    pid_t who = pgid > 0 ? -pgid : -1;
    pid_t r = waitpid(who, &status, flags);
    if (r < 0) {
        if (errno == ECHILD) {
            *kind = 0;
            *value = 0;
            return 0;
        }
        return -errno;
    }
    if (r == 0) {
        *kind = 0;
        *value = 0;
        return 0;
    }
    if (WIFEXITED(status)) {
        *kind = 1;
        *value = WEXITSTATUS(status);
    } else if (WIFSIGNALED(status)) {
        *kind = 2;
        *value = WTERMSIG(status);
    } else if (WIFSTOPPED(status)) {
        *kind = 3;
        *value = WSTOPSIG(status);
    } else if (WIFCONTINUED(status)) {
        *kind = 4;
        *value = SIGCONT;
    } else {
        *kind = 0;
        *value = 0;
    }
    return 0;
}

int32_t brash_job_foreground(int32_t tty, int32_t pgid) {
    if (tcsetpgrp(tty, pgid) != 0) return -errno;
    return 0;
}

int32_t brash_job_signal(int32_t pgid, int32_t sig) {
    pid_t who = pgid > 0 ? -pgid : pgid;
    if (kill(who, sig) != 0) return -errno;
    return 0;
}

int32_t brash_job_owner(int32_t tty) {
    pid_t pgrp = tcgetpgrp(tty);
    if (pgrp < 0) return -errno;
    return (int32_t)pgrp;
}

int32_t brash_pipe(int32_t *out2) {
    int fds[2];
    if (pipe2(fds, O_CLOEXEC) != 0) return -errno;
    *out2 = fds[1];
    return fds[0];
}

int32_t brash_memfd(void) {
    int fd = memfd_create("brash", MFD_CLOEXEC);
    if (fd < 0) return -errno;
    return fd;
}

int32_t brash_chdir(const uint8_t *path) {
    if (path == NULL) return -EINVAL;
    if (chdir((const char *)path) != 0) return -errno;
    return 0;
}

/* Write all of `len` bytes to `fd`. Returns 0 or -errno. */
int32_t brash_fd_write(int32_t fd, const uint8_t *buf, uint64_t len) {
    if (fd < 0 || (buf == NULL && len != 0)) return -EINVAL;
    uint64_t off = 0;
    while (off < len) {
        ssize_t n = write(fd, buf + off, (size_t)(len - off));
        if (n < 0) {
            if (errno == EINTR) continue;
            return -errno;
        }
        if (n == 0) return -EIO;
        off += (uint64_t)n;
    }
    return 0;
}

/* Read up to `len` bytes; returns the byte count (0 at EOF) or -errno. */
int32_t brash_fd_read(int32_t fd, uint8_t *buf, uint64_t len) {
    if (fd < 0 || (buf == NULL && len != 0)) return -EINVAL;
    while (1) {
        ssize_t n = read(fd, buf, (size_t)len);
        if (n < 0) {
            if (errno == EINTR) continue;
            return -errno;
        }
        return (int32_t)n;
    }
}

/* Rewind a captured memfd before a reader inherits it. Returns 0 or -errno. */
int32_t brash_fd_seek(int32_t fd, int64_t offset) {
    if (fd < 0) return -EINVAL;
    if (lseek(fd, (off_t)offset, SEEK_SET) < 0) return -errno;
    return 0;
}

int32_t brash_fd_close(int32_t fd) {
    if (fd < 0) return -EINVAL;
    if (close(fd) != 0) return -errno;
    return 0;
}

/* ------------------------------------------------------------------------- */
/* Builtin support: umask, resource limits, access checks, cwd, random.      */

/* Query the umask with `mask < 0`, or set it and return the previous mask. */
int32_t brash_umask(int32_t mask) {
    if (mask < 0) {
        mode_t old = umask(0);
        umask(old);
        return (int32_t)old;
    }
    return (int32_t)umask((mode_t)mask);
}

/* Resource ids follow fish's ulimit letters: 0 -c, 1 -d, 2 -e, 3 -f, 4 -i,
 * 5 -l, 6 -m, 7 -n, 8 -q, 9 -r, 10 -s, 11 -t, 12 -u, 13 -v, 14 -y. */
static int brash_rlim_resource(int32_t which, int *resource) {
    switch (which) {
        case 0: *resource = RLIMIT_CORE; return 0;
        case 1: *resource = RLIMIT_DATA; return 0;
        case 2: *resource = RLIMIT_NICE; return 0;
        case 3: *resource = RLIMIT_FSIZE; return 0;
        case 4: *resource = RLIMIT_SIGPENDING; return 0;
        case 5: *resource = RLIMIT_MEMLOCK; return 0;
        case 6: *resource = RLIMIT_RSS; return 0;
        case 7: *resource = RLIMIT_NOFILE; return 0;
        case 8: *resource = RLIMIT_MSGQUEUE; return 0;
        case 9: *resource = RLIMIT_RTPRIO; return 0;
        case 10: *resource = RLIMIT_STACK; return 0;
        case 11: *resource = RLIMIT_CPU; return 0;
        case 12: *resource = RLIMIT_NPROC; return 0;
        case 13: *resource = RLIMIT_AS; return 0;
        case 14: *resource = RLIMIT_RTTIME; return 0;
        default: return -EINVAL;
    }
}

/* Returns the raw limit, -1 for unlimited, or -2 on error. */
int64_t brash_rlimit_get(int32_t which, int32_t hard) {
    int resource = 0;
    if (brash_rlim_resource(which, &resource) != 0) return -2;
    struct rlimit rl;
    if (getrlimit((__rlimit_resource_t)resource, &rl) != 0) return -2;
    uint64_t value = hard ? rl.rlim_max : rl.rlim_cur;
    if (value == RLIM_INFINITY) return -1;
    return (int64_t)value;
}

/* A negative `value` means unlimited. Returns 0 or -errno. */
int32_t brash_rlimit_set(int32_t which, int32_t hard, int64_t value) {
    int resource = 0;
    if (brash_rlim_resource(which, &resource) != 0) return -EINVAL;
    struct rlimit rl;
    if (getrlimit((__rlimit_resource_t)resource, &rl) != 0) return -errno;
    rlim_t limit = value < 0 ? RLIM_INFINITY : (rlim_t)value;
    if (hard) {
        rl.rlim_max = limit;
    } else {
        rl.rlim_cur = limit;
    }
    if (setrlimit((__rlimit_resource_t)resource, &rl) != 0) return -errno;
    return 0;
}

/* `mode` uses the POSIX R_OK/W_OK/X_OK values. Returns 0 or -errno. */
int32_t brash_access(const uint8_t *path, int32_t mode) {
    if (path == NULL) return -EINVAL;
    if (access((const char *)path, mode) != 0) return -errno;
    return 0;
}

/* Write the working directory into `buf`; returns its length or -errno. */
int32_t brash_getcwd(uint8_t *buf, uint64_t len) {
    if (buf == NULL || len == 0) return -EINVAL;
    if (getcwd((char *)buf, (size_t)len) == NULL) return -errno;
    return (int32_t)strlen((const char *)buf);
}

int32_t brash_isatty(int32_t fd) {
    return isatty(fd) ? 1 : 0;
}

static uint64_t brash_random_state = 0;

static void brash_random_seed_now(void) {
    uint64_t seed = (uint64_t)getpid();
    seed ^= (uint64_t)time(NULL) << 16;
    seed ^= (uint64_t)(uintptr_t)&brash_random_state;
    brash_random_state = seed == 0 ? 1 : seed;
}

/* An integer in [0, max). A non-positive max returns 0. */
int32_t brash_random(int32_t max) {
    if (brash_random_state == 0) brash_random_seed_now();
    brash_random_state ^= brash_random_state << 13;
    brash_random_state ^= brash_random_state >> 7;
    brash_random_state ^= brash_random_state << 17;
    if (max <= 0) return 0;
    return (int32_t)(brash_random_state % (uint64_t)max);
}

int32_t brash_random_seed(int32_t seed) {
    brash_random_state = seed == 0 ? 1 : (uint64_t)seed;
    return 0;
}

int32_t brash_pid(void) {
    return (int32_t)getpid();
}

/* The executable path from /proc/self/exe; returns its length or -errno. */
int32_t brash_self_path(uint8_t *buf, uint64_t len) {
    if (buf == NULL || len < 2) return -EINVAL;
    ssize_t n = readlink("/proc/self/exe", (char *)buf, (size_t)(len - 1));
    if (n < 0) return -errno;
    buf[n] = 0;
    return (int32_t)n;
}

/* ------------------------------------------------------------------------- */
/* Interactive terminal state: raw mode while the line editor reads keys,    */
/* cooked mode around a command, and the original settings on every exit.  */

static struct termios brash_term_original;
static int32_t brash_term_fd = -1;
static int brash_term_have = 0;
static int brash_term_atexit_registered = 0;

/* Last-resort restore for a normal process exit; a structured return already
 * calls `brash_job_term_restore` first, so this normally finds it done. */
static void brash_term_atexit_restore(void) {
    if (brash_term_have) {
        (void)tcsetattr(brash_term_fd, TCSADRAIN, &brash_term_original);
    }
}

/* Canonical/echo off so each key arrives immediately; ISIG stays on so Ctrl-C
 * interrupts the blocking read, matching fish's cancel path. OPOST stays on so
 * a written newline still becomes CRLF for the terminal. */
int32_t brash_job_term_raw(int32_t fd) {
    if (fd < 0) return -EBADF;
    if (!isatty(fd)) return -ENOTTY;
    if (!brash_term_have || brash_term_fd != fd) {
        if (tcgetattr(fd, &brash_term_original) != 0) return -errno;
        brash_term_fd = fd;
        brash_term_have = 1;
    }
    if (!brash_term_atexit_registered && atexit(brash_term_atexit_restore) == 0) {
        brash_term_atexit_registered = 1;
    }
    struct termios raw = brash_term_original;
    raw.c_lflag &= ~(tcflag_t)(ICANON | ECHO | IEXTEN);
    raw.c_iflag &= ~(tcflag_t)(IXON | ICRNL | INLCR);
    raw.c_cc[VMIN] = 1;
    raw.c_cc[VTIME] = 0;
    if (tcsetattr(fd, TCSADRAIN, &raw) != 0) return -errno;
    return 0;
}

/* Put the saved settings back; safe to call more than once. */
int32_t brash_job_term_restore(int32_t fd) {
    if (!brash_term_have || brash_term_fd != fd) return 0;
    if (tcsetattr(fd, TCSADRAIN, &brash_term_original) != 0) return -errno;
    return 0;
}

/* One blocking read that keeps EINTR visible: a Ctrl-C or resize returns
 * -EINTR so the caller can clear the line or repaint. */
int32_t brash_job_term_read(int32_t fd, uint8_t *buf, uint64_t len) {
    if (fd < 0 || buf == NULL || len == 0) return -EINVAL;
    ssize_t n = read(fd, buf, (size_t)len);
    if (n < 0) return -errno;
    return (int32_t)n;
}

/* Read and clear the SIGWINCH flag. */
int32_t brash_job_resized(void) {
    int32_t was = brash_winch_flag ? 1 : 0;
    brash_winch_flag = 0;
    return was;
}
