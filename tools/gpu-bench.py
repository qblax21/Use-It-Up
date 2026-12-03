"""Measure recipe-reply speed for the 14b and the 7b fallback options, e.g. with and without another GPU program running.

    py tools\\gpu-bench.py <label> [reps=3]      -> appends one JSON line per case to docs/gpu-bench.jsonl

Cases (each starts from "only the 14b loaded", which is the normal state thanks to the preloader):
  14b        warm 14b answers
  7b-gpu     7b on the GPU (Ollama has to unload the 14b to fit it on a 12 GB card)
  7b-cpu     7b on the CPU (num_gpu 0), so the 14b stays in GPU memory
Uses the app's recipe prompt (bench.py v4) on the 'breakfast' pantry.
"""
import json, os, subprocess, sys, time, urllib.request
sys.argv, ARGS = sys.argv[:1] + ['3', 'x', 'x', 'v4'], sys.argv[1:]   # bench.py reads argv at import; we only want its prompt
import importlib.util
spec = importlib.util.spec_from_file_location('bench', os.path.join(os.path.dirname(__file__), 'bench.py'))
src = open(spec.origin, encoding='utf-8').read()
ns = {'sys': sys, 're': __import__('re'), 'json': json}
exec(src[src.index('PANTRIES = {'):src.index('def post(')], ns)
PROMPT = ns['prompt'](ns['PANTRIES']['breakfast'])
LABEL = ARGS[0] if ARGS else 'run'
REPS = int(ARGS[1]) if len(ARGS) > 1 else 3
O = 'http://127.0.0.1:11434'


def call(path, body, timeout=900):
    return urllib.request.urlopen(urllib.request.Request(O + path, json.dumps(body).encode(), {'content-type': 'application/json'}), timeout=timeout)


def loaded():
    return {m['name']: round(m['size_vram'] / 1e9, 1) for m in json.load(urllib.request.urlopen(O + '/api/ps'))['models']}


def unload_all():
    for m in loaded():
        call('/api/generate', {'model': m, 'keep_alive': 0}).read()
    time.sleep(2)


def gpu():
    out = subprocess.run(['nvidia-smi', '--query-gpu=utilization.gpu,memory.used', '--format=csv,noheader,nounits'], capture_output=True, text=True).stdout
    u, m = [int(x) for x in out.strip().split(',')]
    return {'util': u, 'mem_mb': m}


def ask(model, opts):
    t0 = time.perf_counter(); ttft = None; fin = {}
    r = call('/api/chat', {'model': model, 'stream': True, 'format': 'json', 'keep_alive': '4h', 'messages': [{'role': 'user', 'content': PROMPT}],
                           'options': {'num_predict': 400, 'temperature': 0.3, 'num_ctx': 2048, **opts}})
    for line in r:
        j = json.loads(line)
        if j.get('message', {}).get('content') and ttft is None: ttft = time.perf_counter() - t0
        if j.get('done'): fin = j
    return {'ttft': round(ttft, 2), 'total': round(time.perf_counter() - t0, 2), 'load': round(fin.get('load_duration', 0) / 1e9, 2),
            'tps': round(fin['eval_count'] / (fin['eval_duration'] / 1e9), 1)}


def start_14b():
    unload_all(); ask('qwen2.5:14b', {})   # loads it; not counted


out = open(os.path.join(os.path.dirname(__file__), '..', 'docs', 'gpu-bench.jsonl'), 'a', encoding='utf-8')
for case, model, opts in [('14b', 'qwen2.5:14b', {}), ('7b-gpu', 'qwen2.5:7b', {}), ('7b-cpu', 'qwen2.5:7b', {'num_gpu': 0})]:
    start_14b()
    g = gpu()
    runs = [ask(model, opts) for _ in range(REPS)]   # the first run includes any load (switching models)
    rec = {'label': LABEL, 'case': case, 'gpu_before': g, 'loaded_after': loaded(), 'runs': runs, 'when': time.strftime('%Y-%m-%d %H:%M')}
    print(json.dumps(rec), flush=True); out.write(json.dumps(rec) + '\n')
