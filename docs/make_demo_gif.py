from PIL import Image, ImageDraw, ImageFont
import os

W, H = 980, 520
bg = (246, 247, 251)
card = (255, 255, 255)
text = (31, 41, 55)
muted = (107, 114, 128)
green = (22, 163, 74)
blue = (37, 99, 235)
gray = (156, 163, 175)
red = (220, 38, 38)
amber = (217, 119, 6)
border = (229, 231, 235)


def font(size: int):
    for name in ["arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    return ImageFont.load_default()


F = font(18)
F2 = font(14)
FB = font(22)
FS = font(13)

frames_data = [
    ("pending", [("extract", "running", 1, "-"), ("transform", "pending", 0, "-"), ("load", "pending", 0, "-"), ("notify", "pending", 0, "-")], "Run started: extract claimed by worker-1 (3 workers online)"),
    ("running", [("extract", "succeeded", 1, "210 ms"), ("transform", "running", 1, "-"), ("load", "pending", 0, "-"), ("notify", "pending", 0, "-")], "extract succeeded -> transform enqueued"),
    ("running", [("extract", "succeeded", 1, "210 ms"), ("transform", "succeeded", 1, "205 ms"), ("load", "running", 1, "-"), ("notify", "pending", 0, "-")], "transform succeeded -> load enqueued"),
    ("running", [("extract", "succeeded", 1, "210 ms"), ("transform", "succeeded", 1, "205 ms"), ("load", "succeeded", 1, "203 ms"), ("notify", "running", 1, "-")], "load succeeded -> notify enqueued"),
    ("succeeded", [("extract", "succeeded", 1, "210 ms"), ("transform", "succeeded", 1, "205 ms"), ("load", "succeeded", 1, "203 ms"), ("notify", "succeeded", 1, "2 ms")], "Workflow completed successfully (4/4 tasks succeeded)"),
]


def color(status: str):
    return {"succeeded": green, "running": blue, "pending": gray, "failed": red, "skipped": amber}.get(status, gray)


frames = []
for run_status, tasks, note in frames_data:
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    d.text((40, 28), "Fluxckore Workflow Engine", fill=text, font=FB)
    d.text((40, 58), "Run: 8f3a1c2d  |  Workflow: etl_pipeline  |  workers: 3", fill=muted, font=F2)
    rs_color = color(run_status)
    d.rounded_rectangle([760, 30, 940, 62], radius=14, fill=rs_color)
    d.text((798, 38), run_status.upper(), fill=(255, 255, 255), font=F2)
    d.rounded_rectangle([30, 90, 950, 430], radius=12, fill=card, outline=border)
    d.text((50, 108), "Task timeline", fill=text, font=F)
    headers = ["Task", "Handler", "Status", "Attempt", "Duration"]
    xs = [60, 240, 470, 640, 760]
    for x, h in zip(xs, headers):
        d.text((x, 145), h, fill=muted, font=F2)
    d.line([(50, 170), (930, 170)], fill=border, width=1)
    y = 190
    handlers = {"extract": "etl.extract", "transform": "etl.transform", "load": "etl.load", "notify": "notify.log"}
    for name, status, attempt, dur in tasks:
        d.text((60, y), name, fill=text, font=F)
        d.text((240, y), handlers[name], fill=muted, font=FS)
        c = color(status)
        d.rounded_rectangle([470, y - 2, 575, y + 24], radius=10, fill=c)
        d.text((485, y + 2), status, fill=(255, 255, 255), font=FS)
        d.text((660, y), str(attempt), fill=text, font=F)
        d.text((760, y), dur, fill=text, font=F)
        y += 55
        d.line([(50, y - 15), (930, y - 15)], fill=border, width=1)
    d.rounded_rectangle([30, 450, 950, 490], radius=8, fill=(239, 246, 255), outline=(191, 219, 254))
    d.text((50, 462), note, fill=(30, 64, 175), font=F2)
    frames.append(img)

# Hold last frame longer
for _ in range(10):
    frames.append(frames[-1].copy())
out = [frames[0].copy()] * 4 + frames
os.makedirs("docs", exist_ok=True)
out[0].save("docs/demo.gif", save_all=True, append_images=out[1:], duration=900, loop=0)
print("ok", os.path.getsize("docs/demo.gif"))
