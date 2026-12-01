/* Shared parent lease and restoration protocol. Included by hardware backends. */
// Inject only the operations at the hardware boundary. Tests run this same
// protocol/lease/recovery code with fake operations and real pipes/signals.
typedef struct {
    bool (*desktopReady)(void *, bool allowNoExternal);
    // -1 is a read failure, 0 means no usable external, 1 means one is present.
    int (*externalStatus)(void *);
    bool (*identityMatches)(void *);
    bool (*requestPower)(void *, uint32_t);
} PanelOperations;
typedef struct {
    double commandSeconds, leaseSeconds, externalCheckSeconds;
    int pollMilliseconds;
    useconds_t restoreRetryMicroseconds;
} SessionTiming;
static const SessionTiming productionTiming = {3, 10, 1, 100, 250000};

static bool guardedPower(void *context, const PanelOperations *operations, uint32_t requested) {
    if (requested > 1 || !operations->identityMatches(context)) return false;
    return operations->requestPower(context, requested);
}
static bool guardedOff(void *context, const PanelOperations *operations, int inputFD, double deadline,
                       bool allowNoExternal, bool *externalSeen) {
    if (!operations->identityMatches(context)) return false;
    int external = operations->externalStatus(context);
    if (external < 0 || (!allowNoExternal && external == 0)) return false;
    *externalSeen = external > 0;
    // Registry/API inspection can stall. Recheck cancellation after it returns,
    // so delayed preparation cannot issue OFF after the parent's recovery ON.
    struct pollfd control = {inputFD, POLLIN | POLLHUP, 0};
    if (poll(&control, 1, 0) != 0 || interrupted || nowSeconds() >= deadline) return false;
    return operations->requestPower(context, 0);
}
static bool restorePanel(void *context, const PanelOperations *operations, useconds_t retryDelay) {
    for (unsigned attempt = 0; attempt < 3; ++attempt) {
        if (guardedPower(context, operations, 1)) return true;
        if (attempt < 2) usleep(retryDelay);
    }
    return false;
}
static int pollUntil(int inputFD, double deadline, int maximumMilliseconds, short *events) {
    double remaining = deadline - nowSeconds();
    if (remaining <= 0) { *events = 0; return 0; }
    int milliseconds = (int)(remaining * 1000);
    if (milliseconds < 1) milliseconds = 1;
    if (milliseconds > maximumMilliseconds) milliseconds = maximumMilliseconds;
    struct pollfd input = {inputFD, POLLIN | POLLHUP, 0};
    int result = poll(&input, 1, milliseconds);
    *events = input.revents;
    return result;
}
static int runPanelSession(void *context, const PanelOperations *operations,
                           const SessionTiming *timing, int inputFD, int outputFD,
                           bool allowNoExternal) {
    if (!operations->desktopReady(context, allowNoExternal)) return 2;
    double commandDeadline = nowSeconds() + timing->commandSeconds;
    if (dprintf(outputFD, "READY\n") < 0) return 2;
    bool activated = false;
    while (!interrupted && nowSeconds() < commandDeadline && !activated) {
        short events = 0;
        int result = pollUntil(inputFD, commandDeadline, timing->pollMilliseconds, &events);
        if (result < 0 && errno == EINTR) continue;
        if (result < 0 || (events & (POLLERR | POLLNVAL))) return 2;
        if (events & POLLHUP) return 0; // Cancellation before OFF makes no writes.
        if (events & POLLIN) {
            char command = 0;
            ssize_t count = read(inputFD, &command, 1);
            if (count < 0 && errno == EINTR) continue;
            if (count < 0) return 2;
            if (count == 0 || command != '0') return 0;
            activated = true;
        }
    }
    if (!activated || interrupted || nowSeconds() >= commandDeadline) return 2;
    if (!operations->desktopReady(context, allowNoExternal) || interrupted || nowSeconds() >= commandDeadline) return 2;
    // Cancel queued input/EOF before the only OFF attempt. No replay of OFF is
    // possible: once active the only accepted input is a lease-renewing 'K'.
    struct pollfd pending = {inputFD, POLLIN | POLLHUP, 0};
    if (poll(&pending, 1, 0) != 0 || interrupted) return 0;
    double leaseDeadline = nowSeconds() + timing->leaseSeconds;
    bool externalSeen = false;
    bool offOK = guardedOff(context, operations, inputFD, commandDeadline, allowNoExternal, &externalSeen);
    bool statusOK = dprintf(outputFD, "OFF %u\n", offOK ? 1 : 0) >= 0;
    bool ioFailure = false;
    double externalCheck = nowSeconds();
    while (offOK && statusOK && !interrupted && nowSeconds() < leaseDeadline) {
        double now = nowSeconds();
        if (now >= externalCheck) {
            int external = operations->externalStatus(context);
            if (external < 0) break; // A query failure is never permission to stay dark.
            if (external > 0) externalSeen = true;
            else if (externalSeen || !allowNoExternal) break;
            externalCheck = now + timing->externalCheckSeconds;
        }
        double wakeDeadline = leaseDeadline < externalCheck ? leaseDeadline : externalCheck;
        short events = 0;
        int result = pollUntil(inputFD, wakeDeadline, timing->pollMilliseconds, &events);
        if (result < 0 && errno == EINTR) continue;
        if (result < 0 || (events & (POLLERR | POLLNVAL))) { ioFailure = true; break; }
        if (events & POLLHUP) break; // Parent death wins over buffered lease bytes.
        if (interrupted || nowSeconds() >= leaseDeadline) break;
        if (events & POLLIN) {
            char commands[64];
            ssize_t count = read(inputFD, commands, sizeof(commands));
            if (count < 0 && errno == EINTR) continue;
            if (count < 0) { ioFailure = true; break; }
            if (count == 0) break;
            bool keepAlive = true;
            for (ssize_t index = 0; index < count; ++index) {
                if (commands[index] != 'K') { keepAlive = false; break; }
            }
            if (!keepAlive) break;
            leaseDeadline = nowSeconds() + timing->leaseSeconds;
        }
    }
    // Even a rejected OFF can have uncertain side effects. Request ON on the
    // same positively identified panel, with at most three guarded attempts.
    bool restored = restorePanel(context, operations, timing->restoreRetryMicroseconds);
    bool reported = dprintf(outputFD, "RESTORED %u\n", restored ? 1 : 0) >= 0;
    return offOK && restored && statusOK && reported && !ioFailure ? 0 : 3;
}
