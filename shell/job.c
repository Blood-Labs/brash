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
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;

static volatile sig_atomic_t brash_int_flag = 0;

static void brash_int_handler(int sig) {
    (void)sig;
    brash_int_flag = 1;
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
