"""Remeasure early configurations with explicit eigensolver convergence capture."""
from .models import load_solves
from .supervisor import execute

def main():
    for row in load_solves():
        if row['measurement'].get('convergence') is not None: continue
        task={k:v for k,v in row['task'].items() if k!='output'}
        task['audit']='convergence_v1'
        execute(task,timeout=180)

if __name__=='__main__': main()
