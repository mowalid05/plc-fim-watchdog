#!/usr/bin/env python3
"""Repeatable benchmark on temporary synthetic files only."""
import argparse, csv, importlib.util, json, platform, statistics, sys, tempfile, threading, time, tracemalloc
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import fim_watchdog as fim

def timed(fn):
    w,c=time.perf_counter(),time.process_time(); fn(); return time.perf_counter()-w,time.process_time()-c

def scale(n,repeats):
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp); root=base/'PLC_Projects';root.mkdir()
        for i in range(n):
            p=root/f'project_{i//100:04d}';p.mkdir(exist_ok=True);(p/f'{i:05d}.st').write_bytes(b'(* benchmark sample *)\n'.ljust(1024,b' '))
        for i in range(repeats):
            m,k,l=[base/f'{name}_{i}' for name in ('manifest','key','log')]
            bw,bc=timed(lambda:fim.create_baseline(root,m,k));sink=fim.AlertSink(l,quiet=True)
            vw,vc=timed(lambda:fim.verify(root,m,k,sink));assert not sink.alerts
            rows.append(dict(files=n,repeat=i+1,baseline_wall_s=bw,baseline_cpu_s=bc,verify_wall_s=vw,verify_cpu_s=vc))
        tracemalloc.start();fim.verify(root,m,k,fim.AlertSink(l,quiet=True));_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    return rows,dict(files=n,**{key.replace('_wall','').replace('_cpu','_cpu')+'_median':statistics.median(r[key] for r in rows) for key in ('baseline_wall_s','baseline_cpu_s','verify_wall_s','verify_cpu_s')},verify_peak_python_alloc_mib=peak/1024**2)

def monitor(backend,trials):
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);root=base/'PLC_Projects';root.mkdir();p=root/'sample.st';original=b'(* synthetic test *)\n';p.write_bytes(original)
        m,k,l=[base/n for n in ('manifest','key','log')];fim.create_baseline(root,m,k)
        stop,ready=threading.Event(),threading.Event();result=[];observed=[]
        class TimedSink(fim.AlertSink):
            def emit(self,alert):
                super().emit(alert);observed.append((alert.event,time.perf_counter()))
        sink=TimedSink(l,quiet=True,key=fim.load_or_create_key(k,False));interval=.2 if backend=='reconcile' else 30
        t=threading.Thread(target=lambda:result.append(fim.watch(root,m,k,sink,backend=backend,reconcile_interval=interval,heartbeat_interval=1,debounce=.5,stop_event=stop,ready_event=ready)),daemon=True);t.start()
        def wait_event(event,start):
            deadline=time.perf_counter()+5
            while time.perf_counter()<deadline:
                for kind,stamp in observed:
                    if kind==event and stamp>=start:return stamp-start
                time.sleep(.005)
            return None
        samples=[];false=0
        try:
            if not ready.wait(5):raise RuntimeError('Monitor failed to start')
            tracemalloc.start();c=time.process_time();w=time.perf_counter();time.sleep(2);cpu=(time.process_time()-c)/(time.perf_counter()-w)*100;_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
            for i in range(trials):
                time.sleep(.03*(i%5));start=time.perf_counter();p.write_bytes(original+f'(* sample {i} *)\n'.encode());samples.append(wait_event('HASH_MISMATCH',start))
                start=time.perf_counter();p.write_bytes(original)
                if wait_event('RESTORED',start) is None:raise RuntimeError('Restore event missing')
            for i in range(5):
                before=sum(e in ('HASH_MISMATCH','FILE_ADDED','FILE_DELETED') for e,_ in observed)
                if i%2:p.touch()
                else:
                    temp=root/'editor.tmp';temp.write_text('ignored');temp.unlink()
                time.sleep(.85 if backend=='native' else .35)
                false+=int(sum(e in ('HASH_MISMATCH','FILE_ADDED','FILE_DELETED') for e,_ in observed)>before)
        finally:stop.set();t.join(5)
        valid=[x for x in samples if x is not None]
        return dict(backend=backend,reconcile_interval_s=interval,debounce_s=.5,trials=trials,detected=len(valid),detection_rate=len(valid)/trials,latency_ms=[x*1000 if x is not None else None for x in samples],latency_median_ms=statistics.median(valid)*1000 if valid else None,latency_max_ms=max(valid)*1000 if valid else None,benign_operations=5,benign_operations_with_alert=false,observed_false_alert_rate=false/5,idle_cpu_percent_one_core=cpu,idle_peak_python_alloc_mib=peak/1024**2,exit_code=result[0] if result else None)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--sizes',nargs='+',type=int,default=[100,1000,10000]);ap.add_argument('--repeats',type=int,default=3);ap.add_argument('--trials',type=int,default=10);ap.add_argument('--output',type=Path,default=Path('benchmarks/results'));a=ap.parse_args()
    if min(a.sizes+[a.repeats,a.trials])<1:ap.error('positive sizes/repeats/trials required')
    a.output.mkdir(parents=True,exist_ok=True);raw=[];summaries=[]
    for n in a.sizes:
        rows,summary=scale(n,a.repeats);raw+=rows;summaries.append(summary);print(summary,flush=True)
    monitors=[monitor('reconcile',a.trials)];native=bool(importlib.util.find_spec('watchdog'))
    if native:monitors.append(monitor('native',a.trials))
    result=dict(environment=dict(platform=platform.platform(),python=platform.python_version(),machine=platform.machine(),watchdog_available=native),method='Synthetic 1024-byte files; warm local filesystem; CPU time / wall time; tracemalloc measures Python allocations, not total RSS; no real PLC or SIEM.',scalability=summaries,monitor=monitors,native_status='executed' if native else 'not executed: dependency unavailable')
    (a.output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    with (a.output/'scale_runs.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(raw[0]));writer.writeheader();writer.writerows(raw)
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
