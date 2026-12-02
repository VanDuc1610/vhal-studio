"""Wall-clock integration of native electrical telemetry (runtime owns policy)."""
import asyncio
from copy import deepcopy
import math
import time


class PowerTracker:
    INTERVAL = 0.2

    def __init__(self, broadcast, monotonic=time.monotonic):
        self.broadcast, self.clock = broadcast, monotonic
        self.models, self.runs, self.links = {}, {}, []
        self.task = None

    def configure(self, electrical, links=()):
        self.advance()
        self.models = {n['node']: deepcopy(n) for n in electrical.get('nodes', [])}
        self.links = deepcopy(list(links))
        self.runs = {n: r for n, r in self.runs.items() if n in self.models}
        self.recompute()

    def begin(self, node, *, emulator=False):
        self.advance()
        if not self.models.get(node, {}).get('rails'):
            # Legacy generic/unsupported boards have no H1 electrical model.
            self.runs.pop(node, None)
            self.recompute()
            return
        now = self.clock()
        rails = {r['rail']: 0.0 for r in self.models.get(node, {}).get('rails', [])}
        self.runs[node] = dict(active=not emulator, seen=False, start=now, last=now,
                               seconds=0., own={}, current=rails.copy(), area=rails.copy(),
                               peak=rails.copy(), sent=float('-inf'))
        self.recompute()
        if self.task is None:
            self.task = asyncio.create_task(self._pump())

    def advance(self):
        now = self.clock()
        for run in self.runs.values():
            if run['active']:
                dt = max(0., now - run['last'])
                for rail, ma in run['current'].items():
                    run['area'][rail] += ma * dt
                run['seconds'] = max(0., now - run['start'])
                run['last'] = now

    def stop(self, node):
        self.advance()
        if node in self.runs:
            self.runs[node]['active'] = False
        self.recompute()

    def receive(self, node, event):
        run = self.runs.get(node)
        values = event.get('ma')
        if not run or not run['active'] or not isinstance(values, dict):
            return
        if any(not isinstance(k, str) or type(v) not in (int, float)
               or not math.isfinite(v) or v < 0 for k, v in values.items()):
            return
        self.advance()
        run['seen'] = True
        run['own'].update(values)
        self.recompute()

    def recompute(self):
        # Rebuild from own slot currents, so linked loads never accumulate twice.
        totals = {}
        for node, model in self.models.items():
            run = self.runs.get(node)
            values = run['own'] if run and run['active'] else {}
            totals[node] = {r['rail']: sum(values.get(p['slot'], 0.) for p in r['parts'])
                            for r in model['rails']}
        parents = {}
        for node, model in self.models.items():
            if model.get('source', {}).get('source') == 'link':
                wire = next((w for w in self.links if w.get('kind') == 'power'
                             and node in (w['a']['node'], w['b']['node'])), None)
                if wire:
                    own, other = (wire['a'], wire['b']) if wire['a']['node'] == node else (wire['b'], wire['a'])
                    parents[node] = (other['node'], '3V3' if other['pin'] == '3V3' else '5V',
                                     '3V3' if own['pin'] == '3V3' else '5V')

        def total(node, visiting):
            result = totals[node].copy()
            if node in visiting:
                return result  # Invalid cycles must never recurse indefinitely.
            for child, (parent, rail, feed) in parents.items():
                if parent == node and child not in visiting:
                    result[rail] = result.get(rail, 0.) + total(child, visiting | {node}).get(feed, 0.)
            # Runtime lists mcu as a 3V3 part; roll the entire regulator load upstream.
            for rail in self.models[node]['rails']:
                upstream = rail.get('from')
                if upstream in result and upstream != rail['rail']:
                    result[upstream] += result[rail['rail']]
            return result

        for node, run in self.runs.items():
            if not run['active']:
                continue
            run['current'] = total(node, set())
            for rail, ma in run['current'].items():
                run['peak'][rail] = max(run['peak'].get(rail, 0.), ma)

    def measured(self):
        self.advance()
        return {node: dict(seconds=r['seconds'], rails={rail: dict(
                    avg_ma=r['area'][rail] / r['seconds'] if r['seconds'] else ma,
                    peak_ma=r['peak'][rail]) for rail, ma in r['current'].items()})
                for node, r in self.runs.items() if r['seen']}

    def snapshot(self, node):
        run, model = self.runs[node], self.models[node]
        measured = self.measured()[node]
        rails = []
        for rail in model['rails']:
            name, limit = rail['rail'], rail.get('limit_ma')
            ma, peak = run['current'][name], run['peak'][name]
            state = 'over' if limit and ma > limit else 'peak_over' if limit and peak > limit else 'ok'
            rails.append(dict(rail=name, ma=ma, peak_ma=peak, limit_ma=limit, state=state))
        battery = model.get('battery')
        if battery:
            feed = next((r['rail'] for r in model['rails'] if r.get('from') == 'input'), '5V')
            avg = measured['rails'][feed]['avg_ma']
            used = run['area'][feed] / 3600
            battery = dict(kind=battery['kind'], mah=battery['mah'], used_mah=used,
                           avg_ma=avg, hours_left=max(0., battery['mah'] * .8 - used) / avg if avg > 0 else None)
        return dict(type='power_status', node=node, rails=rails, battery=battery)

    async def flush(self):
        self.advance()
        now = self.clock()
        for node, run in self.runs.items():
            if run['active'] and run['seen'] and now - run['sent'] >= self.INTERVAL - 1e-9:
                run['sent'] = now
                await self.broadcast(self.snapshot(node))

    async def _pump(self):
        while True:
            await asyncio.sleep(self.INTERVAL)
            await self.flush()

    async def close(self):
        for node in self.runs:
            self.stop(node)
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None
