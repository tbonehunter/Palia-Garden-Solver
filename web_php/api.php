<?php
// api.php - Server side of the Palia Garden Solver web page (no Flask needed)
//
// The page (index.html + app.js) sends the same requests it sends to the
// Flask version on a PC; this file answers them by running
// palia_garden_solver/web_api.py with the server's Python.
//
//   GET  api.php?action=meta            crops, buffs, limits, today's usage
//   POST api.php?action=decode          read a planner code
//   POST api.php?action=check           check a planner code
//   POST api.php?action=solve           join the line for a solve -> {"job": id}
//   GET  api.php?action=job&id=ID       place in line, progress, then the result
//   POST api.php?action=stop&id=ID      leave the line, or stop early keeping the best
//
// Load protection, all set below or in config.local.php:
//   - MAX_RUNNING solves at once; everyone else waits in a line of up to
//     QUEUE_LIMIT, and each visitor may hold only one place in it
//   - each solve is capped at MAX_TIME seconds
//   - a daily CPU budget (DAILY_CPU_MINUTES): web_api.py records the CPU time
//     every run really used, and no new solves start once today's total
//     reaches the budget
// There is no background program: each waiting browser checks in about once
// a second, and those check-ins also start the next solve when a slot frees.

declare(strict_types=1);

// ---------------------------------------------------------------- settings
// A config.local.php beside this file may define any of these first; it is
// never overwritten by deploy.py. Otherwise these defaults apply.
if (is_file(__DIR__ . '/config.local.php')) {
    require __DIR__ . '/config.local.php';
}
defined('PYTHON')            || define('PYTHON', '/home/nortek/private/gsvenv/bin/python');
defined('SOLVER_DIR')        || define('SOLVER_DIR', '/home/nortek/private/Palia-Garden-Solver/palia_garden_solver');
defined('JOBS_DIR')          || define('JOBS_DIR', '/home/nortek/private/gs_jobs');
defined('MAX_TIME')          || define('MAX_TIME', 40);            // seconds per solve, at most
defined('MAX_RUNNING')       || define('MAX_RUNNING', 1);          // solves at once
defined('QUEUE_LIMIT')       || define('QUEUE_LIMIT', 50);         // places in the waiting line
defined('ONE_PER_VISITOR')   || define('ONE_PER_VISITOR', true);   // one place in line per visitor
defined('DAILY_CPU_MINUTES') || define('DAILY_CPU_MINUTES', 95);   // daily CPU budget for the solver
defined('JOB_KEEP_SECONDS')  || define('JOB_KEEP_SECONDS', 3600);  // then job folders are removed
const MAX_BODY_BYTES = 20000;
const JOB_ID_PATTERN = '/^[a-f0-9]{12}$/';
const START_GRACE_SECONDS = 10;   // a just-started job may not have its pid file yet
const WAIT_TIMEOUT_SECONDS = 20;  // a place in line is dropped if its page stops checking in
const USAGE_KEEP_DAYS = 30;       // daily usage files kept for this long

// ---------------------------------------------------------------- replies
/** Headers sent with every reply, on top of any in .htaccess. */
function security_headers(): void
{
    header('Content-Type: application/json');
    header('Cache-Control: no-store');
    header('X-Content-Type-Options: nosniff');
    header('Referrer-Policy: same-origin');
}

function reply(array $data, int $status = 200): void
{
    $json = json_encode($data);
    http_response_code($status);
    security_headers();
    // An exact length lets the browser finish reading the reply even if the
    // server holds the connection open.
    header('Content-Length: ' . strlen($json));
    echo $json;
    exit;
}

function fail(string $message, int $status = 400): void
{
    reply(['error' => $message], $status);
}

function require_method(string $method): void
{
    if ($_SERVER['REQUEST_METHOD'] !== $method) {
        fail("Use $method for this request.", 405);
    }
}

/** The request body as a JSON object (array), size-checked. */
function read_body(): array
{
    $raw = file_get_contents('php://input', false, null, 0, MAX_BODY_BYTES + 1);
    if ($raw === false || strlen($raw) > MAX_BODY_BYTES) {
        fail('The request is too large.');
    }
    $data = json_decode($raw === '' ? '{}' : $raw, true);
    if (!is_array($data)) {
        fail("The request wasn't valid JSON.");
    }
    return $data;
}

// ---------------------------------------------------------------- daily usage
function ensure_jobs_dir(): void
{
    if (!is_dir(JOBS_DIR) && !mkdir(JOBS_DIR, 0700, true)) {
        fail('Could not create the jobs folder.', 500);
    }
}

/** Today's usage file: one line per run, "time command cpu_seconds". */
function usage_file(): string
{
    return JOBS_DIR . '/usage-' . date('Ymd') . '.txt';
}

/** CPU seconds used today and the number of solves. */
function usage_today(): array
{
    $cpu = 0.0;
    $solves = 0;
    foreach (@file(usage_file(), FILE_IGNORE_NEW_LINES) ?: [] as $line) {
        $parts = explode(' ', $line);
        if (count($parts) === 3) {
            $cpu += (float)$parts[2];
            $solves += $parts[1] === 'solve' ? 1 : 0;
        }
    }
    return ['cpu' => $cpu, 'solves' => $solves];
}

function budget_left(): bool
{
    return usage_today()['cpu'] < DAILY_CPU_MINUTES * 60;
}

function prune_usage_files(): void
{
    foreach (glob(JOBS_DIR . '/usage-*.txt') ?: [] as $f) {
        if (filemtime($f) < time() - USAGE_KEEP_DAYS * 86400) {
            @unlink($f);
        }
    }
}

const BUDGET_USED_MESSAGE = "Today's free solves are used up. Please come back tomorrow, "
                          . 'or download the free Windows version and run it on your own PC.';

// ---------------------------------------------------------------- quick calls
/** Run web_api.py with a command, optionally feeding it JSON; return its reply. */
function run_quick(string $command, ?array $body = null): array
{
    ensure_jobs_dir();
    $spec = [0 => ['pipe', 'r'], 1 => ['pipe', 'w'], 2 => ['pipe', 'w']];
    $env = ['GS_USAGE_FILE' => usage_file(), 'PATH' => '/usr/local/bin:/usr/bin:/bin'];
    // Array form: no shell is involved, so nothing needs escaping.
    $proc = proc_open([PYTHON, 'web_api.py', $command], $spec, $pipes, SOLVER_DIR, $env);
    if (!is_resource($proc)) {
        fail('Could not start the solver.', 500);
    }
    fwrite($pipes[0], $body === null ? '' : json_encode($body));
    fclose($pipes[0]);
    $out = stream_get_contents($pipes[1]);
    $err = stream_get_contents($pipes[2]);
    fclose($pipes[1]);
    fclose($pipes[2]);
    proc_close($proc);
    $data = json_decode((string)$out, true);
    if (!is_array($data)) {
        fail('The solver gave no answer. ' . trim(substr((string)$err, -300)), 500);
    }
    if (isset($data['error'])) {
        fail((string)$data['error']);
    }
    return $data;
}

/** Form data: saved by deploy.py as meta.json, so page loads don't start Python. */
function meta(): array
{
    $saved = __DIR__ . '/meta.json';
    $meta = is_file($saved) ? json_decode((string)file_get_contents($saved), true) : null;
    if (!is_array($meta)) {
        $meta = run_quick('meta');
    }
    $usage = usage_today();
    $meta['max_time'] = MAX_TIME;
    $meta['usage_percent'] = (int)min(100, round(100 * $usage['cpu'] / (DAILY_CPU_MINUTES * 60)));
    return $meta;
}

// ---------------------------------------------------------------- jobs
// A job folder holds request.json, created, visitor and last_seen from the
// start; started and pid once it leaves the line; then progress.json and
// result.json or error.json from web_api.py. A job without "started" is
// waiting in line.

function job_dir(string $id): string
{
    if (!preg_match(JOB_ID_PATTERN, $id)) {
        fail('Unknown job.', 404);
    }
    $dir = JOBS_DIR . '/' . $id;
    if (!is_dir($dir)) {
        fail('That job is no longer known.', 404);
    }
    return $dir;
}

function read_float(string $path): float
{
    return (float)@file_get_contents($path);
}

function job_finished(string $dir): bool
{
    return is_file("$dir/result.json") || is_file("$dir/error.json");
}

function job_waiting(string $dir): bool
{
    return !is_file("$dir/started") && !job_finished($dir);
}

function job_running(string $dir): bool
{
    if (!is_file("$dir/started") || job_finished($dir)) {
        return false;
    }
    if (!is_file("$dir/pid")) {
        return microtime(true) - read_float("$dir/started") < START_GRACE_SECONDS;
    }
    $pid = (int)file_get_contents("$dir/pid");
    return $pid > 0 && is_dir("/proc/$pid");
}

/** End a job with a message the page will show. */
function end_job(string $dir, string $message): void
{
    file_put_contents("$dir/error.json", json_encode(['error' => $message]));
}

function remove_dir(string $dir): void
{
    foreach (glob("$dir/{,.}[!.]*", GLOB_BRACE) ?: [] as $f) {
        is_dir($f) ? remove_dir($f) : @unlink($f);
    }
    @rmdir($dir);
}

/** Who is asking: a one-way hash of their address, never the address itself. */
function visitor_id(): string
{
    return hash('sha256', 'palia-garden-solver|' . ($_SERVER['REMOTE_ADDR'] ?? ''));
}

/** Job folders sorted by when they joined the line, oldest first. */
function all_jobs(): array
{
    $dirs = glob(JOBS_DIR . '/*', GLOB_ONLYDIR) ?: [];
    usort($dirs, fn($a, $b) => read_float("$a/created") <=> read_float("$b/created"));
    return $dirs;
}

/** Start the solver for a job in the background and record its process id. */
function launch_job(string $dir): void
{
    file_put_contents("$dir/started", (string)microtime(true));
    // One simple backgrounded command, so the shell starts the solver
    // directly instead of through a helper that would wait for it. setsid
    // gives it its own session; stdin/stdout/stderr point at files.
    // GS_USAGE_FILE tells web_api.py where to record its CPU time.
    $setsid = is_executable('/usr/bin/setsid') ? '/usr/bin/setsid ' : '';
    $cmd = 'GS_USAGE_FILE=' . escapeshellarg(usage_file()) . ' nohup ' . $setsid
         . escapeshellarg(PYTHON) . ' ' . escapeshellarg(SOLVER_DIR . '/web_api.py')
         . ' run ' . escapeshellarg($dir)
         . ' < /dev/null > ' . escapeshellarg("$dir/log.txt") . ' 2>&1 & echo $!';
    file_put_contents("$dir/pid", trim((string)shell_exec($cmd)));
}

/**
 * Tidy up and move the line along: drop places whose page has gone away,
 * remove old finished jobs, and start waiting jobs while there's a free slot
 * and CPU budget left. Runs under a lock so two requests can't both start
 * the same job.
 */
function pump(): void
{
    ensure_jobs_dir();
    $lock = fopen(JOBS_DIR . '/.lock', 'c');
    flock($lock, LOCK_EX);
    try {
        $now = microtime(true);
        $running = 0;
        $waiting = [];
        foreach (all_jobs() as $dir) {
            if (job_waiting($dir)) {
                if (is_file("$dir/stop")) {
                    end_job($dir, 'You left the line.');
                } elseif ($now - read_float("$dir/last_seen") > WAIT_TIMEOUT_SECONDS) {
                    end_job($dir, 'Your place in line was released because the page stopped checking in.');
                } else {
                    $waiting[] = $dir;
                }
            } elseif (job_running($dir)) {
                $running++;
            } elseif ($now - read_float("$dir/created") > JOB_KEEP_SECONDS) {
                remove_dir($dir);
            }
        }
        while ($waiting && $running < MAX_RUNNING) {
            $dir = array_shift($waiting);
            if (!budget_left()) {
                end_job($dir, BUDGET_USED_MESSAGE);
                continue;
            }
            launch_job($dir);
            $running++;
        }
    } finally {
        flock($lock, LOCK_UN);
        fclose($lock);
    }
}

/** Put a new solve in line (limits checked under the lock); return its id. */
function join_line(array $request): string
{
    ensure_jobs_dir();
    prune_usage_files();
    if (!budget_left()) {
        fail(BUDGET_USED_MESSAGE, 503);
    }
    pump();  // first release places whose pages have gone away
    $lock = fopen(JOBS_DIR . '/.lock', 'c');
    flock($lock, LOCK_EX);
    try {
        $visitor = visitor_id();
        $in_line = 0;
        foreach (all_jobs() as $dir) {
            $active = job_waiting($dir) || job_running($dir);
            $in_line += job_waiting($dir) ? 1 : 0;
            if (ONE_PER_VISITOR && $active && @file_get_contents("$dir/visitor") === $visitor) {
                fail('You already have a solve waiting or running. Please let it finish first.', 429);
            }
        }
        if ($in_line >= QUEUE_LIMIT) {
            fail('The solver is very busy right now. Please try again in a few minutes, '
               . 'or download the free Windows version and run it on your own PC.', 429);
        }
        $request['time'] = max(10, min(MAX_TIME, (int)($request['time'] ?? MAX_TIME)));
        $id = bin2hex(random_bytes(6));
        $dir = JOBS_DIR . '/' . $id;
        mkdir($dir, 0700);
        file_put_contents("$dir/request.json", json_encode($request));
        file_put_contents("$dir/visitor", $visitor);
        file_put_contents("$dir/created", (string)microtime(true));
        file_put_contents("$dir/last_seen", (string)microtime(true));
        return $id;
    } finally {
        flock($lock, LOCK_UN);
        fclose($lock);
    }
}

/** Reply with the job id first (under PHP-FPM the connection closes), then
 *  move the line along, which may start this very job. */
function start_job(array $request): void
{
    $id = join_line($request);
    $json = json_encode(['job' => $id]);
    security_headers();
    header('Content-Length: ' . strlen($json));
    echo $json;
    if (function_exists('fastcgi_finish_request')) {
        fastcgi_finish_request();
    }
    pump();
    exit;
}

function read_json_file(string $path)
{
    return is_file($path) ? json_decode((string)file_get_contents($path), true) : null;
}

/** Typical solve length today, from recent finished jobs, for wait estimates. */
function typical_solve_seconds(): float
{
    $times = [];
    foreach (array_reverse(all_jobs()) as $dir) {
        if (is_file("$dir/result.json") && is_file("$dir/started")) {
            $times[] = filemtime("$dir/result.json") - read_float("$dir/started");
            if (count($times) >= 10) {
                break;
            }
        }
    }
    return $times ? min(MAX_TIME, array_sum($times) / count($times)) : MAX_TIME;
}

/** The job's state for the page: waiting (with place in line), running, done or error. */
function job_status(string $dir): array
{
    $request = read_json_file("$dir/request.json") ?: [];
    $limit = (int)($request['time'] ?? MAX_TIME);
    if (job_waiting($dir)) {
        $ahead = 0;
        foreach (all_jobs() as $other) {
            if ($other === $dir) {
                break;
            }
            $ahead += job_waiting($other) ? 1 : 0;
        }
        $wait = (int)ceil(($ahead + 1) * typical_solve_seconds());
        return ['state' => 'waiting', 'position' => $ahead + 1, 'wait' => $wait,
                'progress' => null, 'error' => null, 'result' => null,
                'elapsed' => 0, 'time_limit' => $limit];
    }
    $result = read_json_file("$dir/result.json");
    $error = read_json_file("$dir/error.json");
    $finished = $result !== null || $error !== null;
    $end = $finished ? (float)filemtime(is_file("$dir/result.json") ? "$dir/result.json" : "$dir/error.json")
                     : microtime(true);
    $started = is_file("$dir/started") ? read_float("$dir/started") : $end;
    $status = [
        'state' => $finished ? ($result !== null ? 'done' : 'error') : 'running',
        'progress' => read_json_file("$dir/progress.json"),
        'error' => $error['error'] ?? null,
        'result' => $result,
        'elapsed' => round(max(0, $end - $started), 1),
        'time_limit' => $limit,
    ];
    if (!$finished && !job_running($dir)) {
        $status['state'] = 'error';
        $status['error'] = 'The solver stopped unexpectedly (the server may have ended it). '
                         . 'Please try again.';
    }
    return $status;
}

// ---------------------------------------------------------------- routes
$action = $_GET['action'] ?? '';
switch ($action) {
    case 'meta':
        reply(meta());
    case 'decode':
        require_method('POST');
        reply(run_quick('decode', read_body()));
    case 'check':
        require_method('POST');
        reply(run_quick('check', read_body()));
    case 'solve':
        require_method('POST');
        start_job(read_body());
    case 'job':
        $dir = job_dir((string)($_GET['id'] ?? ''));
        file_put_contents("$dir/last_seen", (string)microtime(true));
        pump();
        reply(job_status($dir));
    case 'stop':
        require_method('POST');
        touch(job_dir((string)($_GET['id'] ?? '')) . '/stop');
        pump();
        reply(['ok' => true]);
    default:
        fail('Unknown request.', 404);
}
