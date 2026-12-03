"""Who else is using the GPU? Samples Windows' per-process GPU counters (the ones Task Manager shows), no extra installs.

Used by ollama-proxy.py to answer GET /useitup/gpu, so the app can send a request to the faster model when another
program (a game, a sim, a render) is keeping the GPU busy. Ollama's own processes are left out of "other".
    py tools\\gpu_watch.py        -> prints a few samples (for testing)
"""
import ctypes, ctypes.wintypes as wt, collections, os, threading, time

OLLAMA_NAMES = {'ollama.exe', 'ollama app.exe', 'llama-server.exe', 'ollama_llama_server.exe'}
PDH_FMT_DOUBLE = 0x200
PDH_MORE_DATA = 0x800007D2


class _Val(ctypes.Structure):
    _fields_ = [('CStatus', wt.DWORD), ('doubleValue', ctypes.c_double)]


class _Item(ctypes.Structure):
    _fields_ = [('szName', ctypes.c_wchar_p), ('FmtValue', _Val)]


_pdh = ctypes.WinDLL('pdh')
for f in ('PdhOpenQueryW', 'PdhAddEnglishCounterW', 'PdhCollectQueryData', 'PdhGetFormattedCounterArrayW', 'PdhCloseQuery'):
    getattr(_pdh, f).restype = ctypes.c_long
_pdh.PdhOpenQueryW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
_pdh.PdhGetFormattedCounterArrayW.argtypes = [ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
_pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
_k32 = ctypes.WinDLL('kernel32')
_k32.OpenProcess.restype = ctypes.c_void_p
_k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
_k32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, wt.DWORD, ctypes.c_wchar_p, ctypes.POINTER(wt.DWORD)]
_k32.CloseHandle.argtypes = [ctypes.c_void_p]
_names = {}


class _NvMem(ctypes.Structure):
    _fields_ = [('total', ctypes.c_ulonglong), ('free', ctypes.c_ulonglong), ('used', ctypes.c_ulonglong)]


class Nvml:
    """Total GPU memory in use, from NVIDIA's own library (what nvidia-smi shows). Windows' per-process memory counters
    are not trustworthy here (one system process reported 55 GB on a 12 GB card)."""

    def __init__(self):
        self.dev = None
        try:
            self.lib = ctypes.WinDLL('nvml.dll')
            if self.lib.nvmlInit_v2() == 0:
                d = ctypes.c_void_p()
                if self.lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(d)) == 0:
                    self.dev = d
        except OSError:
            pass

    def mem_mb(self):
        if self.dev is None:
            return None
        m = _NvMem()
        if self.lib.nvmlDeviceGetMemoryInfo(self.dev, ctypes.byref(m)) != 0:
            return None
        return round(m.used / 2**20), round(m.total / 2**20)


def proc_name(pid):
    if pid not in _names:
        name = '?'
        h = _k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            buf = ctypes.create_unicode_buffer(1024); n = wt.DWORD(1024)
            if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                name = os.path.basename(buf.value)
            _k32.CloseHandle(h)
        _names[pid] = name
    return _names[pid]


def _array(counter):
    size, count = wt.DWORD(0), wt.DWORD(0)
    r = _pdh.PdhGetFormattedCounterArrayW(counter, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
    if (r & 0xFFFFFFFF) != PDH_MORE_DATA:
        return []
    buf = (ctypes.c_byte * size.value)()
    if _pdh.PdhGetFormattedCounterArrayW(counter, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), buf) != 0:
        return []
    items = ctypes.cast(buf, ctypes.POINTER(_Item))
    return [(items[i].szName, items[i].FmtValue.doubleValue) for i in range(count.value) if items[i].FmtValue.CStatus in (0, 1)]


def _pid(instance):
    try:
        return int(instance.split('_')[1]) if instance.startswith('pid_') else None
    except ValueError:
        return None


class GpuWatch:
    """Background sampler. snapshot() -> dict for the app (see ollama-proxy.py)."""

    def __init__(self, every=2.0, window=10.0):
        self.every, self.keep = every, max(1, int(window / every))
        self.samples = collections.deque(maxlen=self.keep)
        self.error = None
        self.nvml = Nvml()
        threading.Thread(target=self._run, daemon=True).start()

    def _open(self):
        q = ctypes.c_void_p()
        if _pdh.PdhOpenQueryW(None, None, ctypes.byref(q)) != 0:
            raise OSError('PdhOpenQuery failed')
        util, mem = ctypes.c_void_p(), ctypes.c_void_p()
        if _pdh.PdhAddEnglishCounterW(q, r'\GPU Engine(*)\Utilization Percentage', None, ctypes.byref(util)) != 0 or \
           _pdh.PdhAddEnglishCounterW(q, r'\GPU Process Memory(*)\Dedicated Usage', None, ctypes.byref(mem)) != 0:
            raise OSError('this PC has no GPU performance counters')
        _pdh.PdhCollectQueryData(q)
        return q, util, mem

    def _run(self):
        q = None; opened = 0
        while True:
            try:
                if q is None or time.time() - opened > 60:   # re-open now and then so new processes are always included
                    if q is not None:
                        _pdh.PdhCloseQuery(q)
                    q, util, mem = self._open(); opened = time.time(); time.sleep(self.every)
                _pdh.PdhCollectQueryData(q)
                per = collections.defaultdict(float)   # pid -> busiest engine %, like Task Manager's GPU column
                for inst, v in _array(util):
                    p = _pid(inst)
                    if p is not None:
                        per[p] = max(per[p], v)
                vram = collections.defaultdict(float)
                for inst, v in _array(mem):
                    p = _pid(inst)
                    if p is not None:
                        vram[p] += v / 2**20
                self.samples.append({'t': time.time(), 'util': dict(per), 'vram': dict(vram), 'nv': self.nvml.mem_mb()})
                self.error = None
            except Exception as e:
                self.error = str(e); q = None
            time.sleep(self.every)

    def snapshot(self):
        s = list(self.samples)
        if not s:
            return {'available': False, 'error': self.error or 'no samples yet'}
        mine = lambda p: proc_name(p).lower() in OLLAMA_NAMES
        avg = collections.defaultdict(float)
        for x in s:
            for p, v in x['util'].items():
                avg[p] += v / len(s)
        others = sorted(((v, p) for p, v in avg.items() if not mine(p)), reverse=True)
        top_v, top_p = others[0] if others else (0.0, None)
        ollama_mb = round(sum(v for p, v in s[-1]['vram'].items() if mine(p)))   # Ollama's own entry is consistent with nvidia-smi
        nv = s[-1]['nv']
        return {
            'available': True,
            'other_util': round(top_v, 1),                                   # busiest other program, % over the window
            'other_name': proc_name(top_p) if top_p else None,
            'other_vram_mb': max(0, nv[0] - ollama_mb) if nv else None,      # everything on the card that isn't Ollama
            'ollama_util': round(sum(v for p, v in avg.items() if mine(p)), 1),
            'ollama_vram_mb': ollama_mb,
            'total_vram_mb': nv[1] if nv else None,
            'window_s': round(s[-1]['t'] - s[0]['t'] + self.every),
        }


if __name__ == '__main__':
    w = GpuWatch()
    for _ in range(6):
        time.sleep(2.5)
        print(w.snapshot())
