"""Sample Docker resources during eight fixed service checks."""
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

names = ["spectre-"+s for s in "central traffic http ssh ftp tcp udp".split()]


def samples():
    for _ in range(4):
        print(time.strftime("%H:%M:%S"), flush=True)
        subprocess.run(["docker", "stats", "--no-stream", "--format",
                        "{{.Name}} {{.CPUPerc}} {{.MemUsage}}", *names], check=True, timeout=15)


with ThreadPoolExecutor(max_workers=1) as pool:
    result = pool.submit(samples)
    for _ in range(8):
        subprocess.run(["docker", "exec", "spectre-traffic", "python", "check.py"],
                       check=True, timeout=12)
        time.sleep(.8)
    result.result()
