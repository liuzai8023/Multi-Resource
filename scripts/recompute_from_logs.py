#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Verify the reported results directly from the included raw logs.

No cloud account is required. For each solution folder this script recomputes
the execution time and the platform charge from the per-task timing records in
run_*/map_results.json and run_*/reduce_results.json, then compares them with
the model-solved values stored in summary.json.

Cost model (Alibaba Cloud Function Compute, CU billing, calibrated):
    CU price          : 0.00011 CNY per CU (verified against the console bill)
    vCPU conversion   : vCPU seconds        -> 1.00 CU per vCPU*s
    memory conversion : memory GB seconds   -> 0.15 CU per GB*s
    vCPU:memory ratio : 2:3  (0.667 vCPU per GB, derived from the console bill)
    invocation        : 75 CU per 10,000 calls (0.0075 CU per call)

    cost = (0.667 * GB_s + 0.15 * GB_s + 0.0075 * calls) * 0.00011  [CNY]

where GB_s is the sum over all function instances of
(memory_GB * billed duration seconds), i.e. the per-instance execution time
recorded in the logs (the platform does not bill scheduling overhead).
"""
import json
import os
import statistics

CU_PRICE = 0.00011
MEM_CU = 0.15
VCPU_PER_GB = 0.667
INV_CU = 75 / 10000.0


def task_sum(path):
    data = json.load(open(path, encoding='utf-8'))
    total = 0.0
    calls = 0
    for item in data:
        if item.get('success') and 'timing' in item.get('result', {}):
            total += item['result']['timing'].get('total', 0.0)
            calls += 1
    return total, calls


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    sol_dir = os.path.join(os.path.dirname(base), 'solutions')
    print(f"{'solution':<22} {'mem':>5} {'red':>4} "
          f"{'time(mean)':>10} {'model_t':>8} {'acc':>6} "
          f"{'cost(mean)':>10} {'model_c':>9} {'acc':>6}")
    worst = 100.0
    for name in sorted(os.listdir(sol_dir)):
        if not name.startswith('solution_'):
            continue
        d = os.path.join(sol_dir, name)
        cfg = json.load(open(os.path.join(d, 'config.json'), encoding='utf-8'))
        summ = json.load(open(os.path.join(d, 'summary.json'), encoding='utf-8'))
        map_gb = cfg['mapper_memory_mb'] / 1024.0
        red_gb = cfg['reducer_memory_mb'] / 1024.0

        times, costs = [], []
        for k in range(1, 4):
            run = os.path.join(d, f'run_{k}')
            mt, mcalls = task_sum(os.path.join(run, 'map_results.json'))
            rt, rcalls = task_sum(os.path.join(run, 'reduce_results.json'))
            gbs = map_gb * mt + red_gb * rt
            cu = VCPU_PER_GB * gbs + MEM_CU * gbs + INV_CU * (mcalls + rcalls)
            costs.append(cu * CU_PRICE)
            timing = json.load(open(os.path.join(run, 'timing.json'), encoding='utf-8'))
            times.append(timing['map_wall'] + timing['reduce_wall'])

        t_mean = statistics.mean(times)
        c_mean = statistics.mean(costs)
        t_acc = (1 - abs(summ['model_time_s'] - t_mean) / t_mean) * 100
        c_acc = (1 - abs(summ['model_cost_cny'] - c_mean) / c_mean) * 100
        worst = min(worst, t_acc, c_acc)
        print(f"{name:<22} {cfg['mapper_memory_mb']:>5} {cfg['num_reduce_tasks']:>4} "
              f"{t_mean:>10.2f} {summ['model_time_s']:>8.2f} {t_acc:>5.1f}% "
              f"{c_mean * 100:>8.2f}   {summ['model_cost_cny'] * 100:>7.2f} {c_acc:>5.1f}%")
    print(f'\nlowest accuracy reproduced: {worst:.1f}%')


if __name__ == '__main__':
    main()
