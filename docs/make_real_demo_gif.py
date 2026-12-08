import os, json, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///./docs_demo.db"
os.environ["REDIS_URL"] = "redis://localhost:6379/15"

from engine.app.db import SessionLocal, engine
from engine.app.models.db import Base, Run
from engine.app.core.orchestrator import create_workflow, create_run
from engine.app.worker import process_message
from engine.tests.conftest import FakeRedis
from PIL import Image, ImageDraw, ImageFont

# Setup DB
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
redis = FakeRedis()
queue = "workflow:ready"

definition = {
    "name": "etl_pipeline",
    "description": "ETL demo",
    "tasks": [
        {"name": "extract", "handler": "etl.extract", "params": {"source": "customers.csv", "count": 3, "sleep_seconds": 0}},
        {"name": "transform", "handler": "etl.transform", "depends_on": ["extract"], "params": {"factor": 2, "sleep_seconds": 0, "records": [{"id":1,"value":10},{"id":2,"value":20}]}},
        {"name": "load", "handler": "etl.load", "depends_on": ["transform"], "params": {"destination": "warehouse", "sleep_seconds": 0, "records": [{"id":1,"value":20},{"id":2,"value":40}]}},
        {"name": "notify", "handler": "notify.log", "depends_on": ["load"], "params": {"channel": "console", "message": "ETL finished"}},
    ],
}

db = SessionLocal()
wf = create_workflow(db, definition)
run = create_run(db, redis, queue, wf.id, {})
db.commit()
run_id = run.id

snapshots = []

def snapshot(note=""):
    db2 = SessionLocal()
    r = db2.get(Run, run_id)
    tasks = []
    for t in r.task_runs:
        tasks.append({"name": t.task_name, "status": t.status.value, "attempt": t.attempt_count, "dur": (f"{t.duration_ms} ms" if t.duration_ms is not None else "-"), "handler": t.handler})
    snapshots.append({"run_status": r.status.value, "tasks": tasks, "note": note})
    db2.close()

snapshot("Run created; ready tasks enqueued (workers=3)")

# Process queue step by step
steps = 0
while redis.lists.get(queue) and steps < 10:
    raw = redis.lists[queue].pop(0)
    msg = json.loads(raw)
    # show running state by claiming? easier to just process and snapshot after
    process_message(redis, queue, f"worker-{(steps%3)+1}", 300, msg)
    db3 = SessionLocal()
    r = db3.get(Run, run_id)
    last = [t for t in r.task_runs if t.worker_id]
    who = last[-1].worker_id if last else f"worker-{(steps%3)+1}"
    db3.close()
    snapshot(f"Processed by {who}; queue={len(redis.lists.get(queue, []))}")
    steps += 1

# Render GIF
W,H=980,520
bg=(246,247,251); card=(255,255,255); text=(31,41,55); muted=(107,114,128)
green=(22,163,74); blue=(37,99,235); gray=(156,163,175); red=(220,38,38); amber=(217,119,6); border=(229,231,235)

def font(size):
    for name in ["arial.ttf","segoeui.ttf","DejaVuSans.ttf"]:
        try: return ImageFont.truetype(name,size)
        except: pass
    return ImageFont.load_default()
F=font(18); F2=font(14); FB=font(22); FS=font(13)
def color(status): return {"succeeded":green,"running":blue,"pending":gray,"failed":red,"skipped":amber}.get(status,gray)

frames=[]
for snap in snapshots:
    img=Image.new('RGB',(W,H),bg); d=ImageDraw.Draw(img)
    d.text((40,28),"Fluxckore Workflow Engine",fill=text,font=FB)
    d.text((40,58),f"Run: {run_id[:8]}  |  Workflow: etl_pipeline  |  workers: 3 (simulated)",fill=muted,font=F2)
    rs_color=color(snap['run_status'])
    d.rounded_rectangle([760,30,940,62],radius=14,fill=rs_color)
    d.text((798,38),snap['run_status'].upper(),fill=(255,255,255),font=F2)
    d.rounded_rectangle([30,90,950,430],radius=12,fill=card,outline=border)
    d.text((50,108),"Task timeline (real engine execution)",fill=text,font=F)
    headers=["Task","Handler","Status","Attempt","Duration"]
    xs=[60,240,470,640,760]
    for x,h in zip(xs,headers): d.text((x,145),h,fill=muted,font=F2)
    d.line([(50,170),(930,170)],fill=border,width=1)
    y=190
    for t in snap['tasks']:
        d.text((60,y),t['name'],fill=text,font=F)
        d.text((240,y),t['handler'],fill=muted,font=FS)
        c=color(t['status'])
        d.rounded_rectangle([470,y-2,575,y+24],radius=10,fill=c)
        d.text((485,y+2),t['status'],fill=(255,255,255),font=FS)
        d.text((660,y),str(t['attempt']),fill=text,font=F)
        d.text((760,y),t['dur'],fill=text,font=F)
        y+=55
        d.line([(50,y-15),(930,y-15)],fill=border,width=1)
    d.rounded_rectangle([30,450,950,490],radius=8,fill=(239,246,255),outline=(191,219,254))
    d.text((50,462),snap['note'],fill=(30,64,175),font=F2)
    frames.append(img)

for _ in range(12): frames.append(frames[-1].copy())
out=[frames[0].copy()]*4 + frames
out[0].save('docs/demo.gif', save_all=True, append_images=out[1:], duration=900, loop=0)
print('frames',len(snapshots),'gif','docs/demo.gif')
db.close()
os.remove('./docs_demo.db') if os.path.exists('./docs_demo.db') else None
