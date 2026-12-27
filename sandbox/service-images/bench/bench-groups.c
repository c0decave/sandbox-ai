/* sandbox-ai's workbench: dropbear logs root in as root, yet calls initgroups() first, and setgroups() needs
 * CAP_SETGID even for the groups a process has already. The workbench has no SETGID (it would let a process take
 * Tor Browser's group, which the sandbox's firewall lets reach Tor), so dropbear alone gets these two answered as
 * done without a change (LD_PRELOAD of bench-service; its sessions start without it: dropbear clears their
 * environment). Nothing else is replaced. */
#define _GNU_SOURCE
#include <grp.h>
#include <stddef.h>
#include <sys/types.h>

int setgroups(size_t size, const gid_t *list) {
    (void)size;
    (void)list;
    return 0;
}

int initgroups(const char *user, gid_t group) {
    (void)user;
    (void)group;
    return 0;
}
