"""Evaluation-only diagnostics. Never include generated text in the counters."""
import collections
import plistlib
import re
import subprocess


def repetition(text):
    words = text.split()
    count = len(words)
    largest = max(collections.Counter(zip(*(words[i:] for i in range(8)))).values(), default=0)
    ratio = len(set(words))/max(1,count)
    return dict(words=count, unique_fraction=round(ratio,4), repeated_eight=largest,
                loop=count >= 256 and largest >= 10 and ratio < .2)


def sample():
    result = {}
    try:
        values = subprocess.check_output(["/usr/sbin/sysctl","-n","kern.memorystatus_vm_pressure_level",
                                          "vm.swapusage"], stderr=subprocess.DEVNULL, timeout=1, text=True)
        pressure, swap = values.split("\n",1)
        result["pressure"] = int(pressure)
        match = re.search(r"used\s*=\s*([\d.]+)M",swap)
        if match:
            result["swap_mib"] = float(match[1])
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    try:
        raw = subprocess.check_output(["/usr/sbin/ioreg","-r","-c","AGXAccelerator","-d","1","-a"],
                                      stderr=subprocess.DEVNULL, timeout=1)
        gpu = plistlib.loads(raw)[0]["PerformanceStatistics"]
        for key, name in [("Alloc system memory","gpu_allocated_mib"),("In use system memory","gpu_used_mib")]:
            if type(gpu.get(key)) is int:
                result[name] = round(gpu[key]/2**20,1)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError, KeyError, TypeError, plistlib.InvalidFileException):
        pass
    return result


def measure(run):
    # Publish a fresh snapshot so the queue can serialize concurrently.
    stats = run.get("memory", {})
    current = sample()
    peaks = dict(stats.get("peak", {}))
    for k,v in current.items():
        peaks[k] = max(v,peaks.get(k,v))
    run["memory"] = dict(before=stats.get("before",current), peak=peaks, latest=current,
                         samples=stats.get("samples",0)+1, scope="system")
