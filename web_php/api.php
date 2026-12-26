<?php
// api.php - Server side of the Palia Garden Solver web page (no Flask needed)
//
// The page (index.html + app.js) sends the same requests it sends to the
// Flask version on a PC; this file answers them by running
// palia_garden_solver/web_api.py with the server's Python.
//
//   GET  api.php?action=meta            crops, buffs, fertilisers
//   POST api.php?action=decode          read a planner code
//   POST api.php?action=check           check a planner code
//   POST api.php?action=solve           start a solve -> {"job": id}
//   GET  api.php?action=job&id=ID       progress, then the result or an error
//   POST api.php?action=stop&id=ID      stop early, keeping the best so far
//
// Solves run in the background as `web_api.py run <job folder>`; their files
// live in JOBS_DIR, outside the website. Limits below protect the hosting
// account: a maximum solve time and how many solves may run at once.
//
// Keep this folder password-protected: anyone who can reach this file can
// start solves.

declare(strict_types=1);

// ---------------------------------------------------------------- settings
// A config.local.php beside this file may define any of these first (used
// for testing); otherwise these server defaults apply.
if (is_file(__DIR__ . '/config.local.php')) {
    require __DIR__ . '/config.local.php';
}
defined('PYTHON')           || define('PYTHON', '/home/nortek/private/gsvenv/bin/python');
defined('SOLVER_DIR')       || define('SOLVER_DIR', '/home/nortek/private/Palia-Garden-Solver/palia_garden_solver');
defined('JOBS_DIR')         || define('JOBS_DIR', '/home/nortek/private/gs_jobs');
defined('MAX_TIME')         || define('MAX_TIME', 40);          // seconds per solve, at most
defined('MAX_RUNNING')      || define('MAX_RUNNING', 1);        // solves at once
defined('JOB_KEEP_SECONDS') || define('JOB_KEEP_SECONDS', 3600); // then job folders are removed
const MAX_BODY_BYTES = 20000;
const JOB_ID_PATTERN = '/^[a-f0-9]{12}$/';

// ---------------------------------------------------------------- replies
function reply(array $data, int $status = 200): void
{
    $json = json_encode($data);
    http_response_code($status);
    header('Content-Type: application/json');
    header('Cache-Control: no-store');
    // An exact length lets the browser finish reading the reply even if the
    // server holds the connection open (as some hosts do while a background
    // solve is running).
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

// ---------------------------------------------------------------- quick calls
/** Run web_api.py with a command, optionally feeding it JSON; return its reply. */
function run_quick(string $command, ?array $body = null): array
{
    $spec = [0 => ['pipe', 'r'], 1 => ['pipe', 'w'], 2 => ['pipe', 'w']];
    // Array form: no shell is involved, so nothing needs escaping.
    $proc = proc_open([PYTHON, 'web_api.py', $command], $spec, $pipes, SOLVER_DIR);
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

// ---------------------------------------------------------------- jobs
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

function job_finished(string $dir): bool
{
    return is_file("$dir/result.json") || is_file("$dir/error.json");
}

const START_GRACE_SECONDS = 10;  // a job may not have its pid file yet

function process_alive(string $dir): bool
{
    if (!is_file("$dir/pid")) {
        return microtime(true) - job_started($dir) < START_GRACE_SECONDS;
    }
    $pid = (int)file_get_contents("$dir/pid");
    return $pid > 0 && is_dir("/proc/$pid");
}

function job_started(string $dir): float
{
    return (float)@file_get_contents("$dir/started");
}

function remove_dir(string $dir): void
{
    foreach (glob("$dir/{,.}[!.]*", GLOB_BRACE) ?: [] as $f) {
        is_dir($f) ? remove_dir($f) : @unlink($f);
    }
    @rmdir($dir);
}

/** Count running solves and remove old finished job folders. */
function count_running_and_prune(): int
{
    $running = 0;
    foreach (glob(JOBS_DIR . '/*', GLOB_ONLYDIR) ?: [] as $dir) {
        $age = microtime(true) - job_started($dir);
        if (!job_finished($dir) && process_alive($dir) && $age < MAX_TIME + 120) {
            $running++;
        } elseif ($age > JOB_KEEP_SECONDS) {
            remove_dir($dir);
        }
    }
    return $running;
}

/** Create the job folder (limit checked under a lock) and return its id. */
function create_job(array $request): string
{
    if (!is_dir(JOBS_DIR) && !mkdir(JOBS_DIR, 0700, true)) {
        fail('Could not create the jobs folder.', 500);
    }
    // Hold a lock while checking the limit and creating the job, so two
    // clicks at the same moment can't both start a solve.
    $lock = fopen(JOBS_DIR . '/.lock', 'c');
    flock($lock, LOCK_EX);
    try {
        if (count_running_and_prune() >= MAX_RUNNING) {
            fail('Another solve is running. Please try again in a minute.', 429);
        }
        $request['time'] = max(10, min(MAX_TIME, (int)($request['time'] ?? MAX_TIME)));
        $id = bin2hex(random_bytes(6));
        $dir = JOBS_DIR . '/' . $id;
        mkdir($dir, 0700);
        file_put_contents("$dir/request.json", json_encode($request));
        file_put_contents("$dir/started", (string)microtime(true));
        return $id;
    } finally {
        flock($lock, LOCK_UN);
        fclose($lock);
    }
}

/** Start the solver for a job in the background and record its process id. */
function launch_job(string $id): void
{
    $dir = JOBS_DIR . '/' . $id;
    // One simple backgrounded command (no "cd ... &&" list), so the shell
    // starts the solver directly instead of through a helper process that
    // would wait for it and keep this request open. setsid gives it its own
    // session; stdin/stdout/stderr point at files, not at the web server.
    // (web_api.py also closes any other inherited handles.)
    $setsid = is_executable('/usr/bin/setsid') ? '/usr/bin/setsid ' : '';
    $cmd = 'nohup ' . $setsid . escapeshellarg(PYTHON) . ' '
         . escapeshellarg(SOLVER_DIR . '/web_api.py') . ' run ' . escapeshellarg($dir)
         . ' < /dev/null > ' . escapeshellarg("$dir/log.txt") . ' 2>&1 & echo $!';
    $pid = trim((string)shell_exec($cmd));
    file_put_contents("$dir/pid", $pid);
}

/** Reply with the job id, then start it. Under PHP-FPM the reply is sent
 *  and the connection closed first, so the page never waits on the solver. */
function start_job(array $request): void
{
    $id = create_job($request);
    $json = json_encode(['job' => $id]);
    header('Content-Type: application/json');
    header('Cache-Control: no-store');
    header('Content-Length: ' . strlen($json));
    echo $json;
    if (function_exists('fastcgi_finish_request')) {
        fastcgi_finish_request();
    }
    launch_job($id);
    exit;
}

function read_json_file(string $path)
{
    return is_file($path) ? json_decode((string)file_get_contents($path), true) : null;
}

/** The same shape the Flask version's /api/job/<id> returns. */
function job_status(string $dir): array
{
    $request = read_json_file("$dir/request.json") ?: [];
    $result = read_json_file("$dir/result.json");
    $error = read_json_file("$dir/error.json");
    $finished = $result !== null || $error !== null;
    $end = $finished ? (float)filemtime(is_file("$dir/result.json") ? "$dir/result.json" : "$dir/error.json")
                     : microtime(true);
    $status = [
        'state' => $finished ? ($result !== null ? 'done' : 'error') : 'running',
        'progress' => read_json_file("$dir/progress.json"),
        'error' => $error['error'] ?? null,
        'result' => $result,
        'elapsed' => round($end - job_started($dir), 1),
        'time_limit' => (int)($request['time'] ?? MAX_TIME),
    ];
    if (!$finished && !process_alive($dir)) {
        $status['state'] = 'error';
        $status['error'] = 'The solver stopped unexpectedly (the server may have ended it). '
                         . 'Try a shorter time limit.';
    }
    return $status;
}

// ---------------------------------------------------------------- routes
$action = $_GET['action'] ?? '';
switch ($action) {
    case 'meta':
        $meta = run_quick('meta');
        $meta['max_time'] = MAX_TIME;
        reply($meta);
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
        reply(job_status(job_dir((string)($_GET['id'] ?? ''))));
    case 'stop':
        require_method('POST');
        touch(job_dir((string)($_GET['id'] ?? '')) . '/stop');
        reply(['ok' => true]);
    default:
        fail('Unknown request.', 404);
}
