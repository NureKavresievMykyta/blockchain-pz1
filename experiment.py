import csv
import time
import statistics
import math
from PIL import Image,ImageDraw,ImageFont
from chain import block

im = Image.new('RGB',(1000,620),'white')
draw = ImageDraw.Draw(im)
def label(x,y,text,size=20):
    draw.text((x,y),text,font=ImageFont.load_default(size),fill='#173451',anchor='mm')

series = []
with open('times.csv','w',newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['difficulty','run','seconds','attempts'])
    for d in range(1,5):
        samples = []
        for i in range(10):
            start = time.perf_counter()
            b = block(i+1,'0'*64,1700000000+i,d,[dict(to='1'*64,amount=50,height=i+1)])
            t = time.perf_counter()-start
            samples.append(t)
            writer.writerow([d,i+1,t,b['header']['nonce']+1])
        series.append((min(samples),statistics.mean(samples),max(samples)))
        print(d,series[-1])

low = math.floor(math.log10(min(a for a,b,c in series)))-1
high = math.ceil(math.log10(max(c for a,b,c in series)))+1
def y(t):
    return 515-420*(math.log10(t)-low)/(high-low)

label(500,32,'Proof of Work    /    Mean mining time (seconds, log scale)',28)
label(500,66,'Vertical bars show min and max across 10 runs per level',18)
for k in range(low,high+1):
    v = y(10**k)
    draw.line((115,v,945,v),'#d6e1ec')
    label(65,v,f'1e{k}')
points = []
for d,(a,b,c) in enumerate(series,1):
    x = 220+(d-1)*200
    points.append((x,y(b)))
    draw.line((x,y(a),x,y(c)),'#138779',4)
    for t in (a,c):
        draw.line((x-10,y(t),x+10,y(t)),'#138779',3)
    label(x,542,str(d))
    label(x+61,y(b)-15,f'{b:.3g}',17)
draw.line(points,'#173451',3)
for x,v in points:
    draw.ellipse((x-7,v-7,x+7,v+7),'#173451')
label(500,585,'Difficulty (leading hexadecimal zeros)',22)
im.save('mining.png')
