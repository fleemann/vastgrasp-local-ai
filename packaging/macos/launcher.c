/* Finder and the command line enter exactly the same embedded Python application. */
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char buf[PATH_MAX], path[PATH_MAX];
    uint32_t len = sizeof(buf);
    if (_NSGetExecutablePath(buf, &len) || !realpath(buf, path)) return 1;
    char *name = strrchr(path, '/');
    if (!name) return 1;
    *name = '\0';
    char *python = NULL, *entry = NULL, *ca = NULL;
    if (asprintf(&python, "%s/../Resources/python/bin/python3", path) < 0 ||
        asprintf(&entry, "%s/../Resources/Client/device.py", path) < 0 ||
        asprintf(&ca, "%s/../Resources/cacert.pem", path) < 0 || setenv("SSL_CERT_FILE", ca, 1))
        return 1;
    char **args = calloc((size_t)argc + 5, sizeof(*args));
    if (!args) return 1;
    args[0] = python;
    args[1] = "-I";
    args[2] = "-B";
    args[3] = entry;
    memcpy(args + 4, argv + 1, (size_t)(argc - 1) * sizeof(*args));
    execv(python, args);
    perror("VastGrasp");
    return 1;
}
