"""Sweep a mesh shell along the existing route through the nine event nodes."""
from bisect import bisect_right
from math import cos, pi, sin

from mathutils import Vector


def build(scene, main, data, amp, cage, materials, *, hybrid=False):
    route, times, widths, stations = [], [], [], []
    node_widths = [2.32,2.20,3.15,2.92,3.38,3.48,3.15,3.10,2.62]
    for i, (a,b) in enumerate(zip(main,main[1:]),1):
        curve=scene.objects[f'{i:02} → {i+1:02} · viewer direction']
        points=[curve.matrix_world @ Vector(p.co[:3]) for p in curve.data.splines[0].points]
        length=sum((q-p).length for p,q in zip(points,points[1:]))
        travelled=0
        if i==1:
            stations.append(0)
            route.append(points[0])
            times.append(a['time'])
            widths.append(node_widths[0])
        for j,(p,q) in enumerate(zip(points,points[1:]),1):
            travelled+=(q-p).length
            alpha=travelled/length
            route.append(q)
            times.append(a['time']+alpha*(b['time']-a['time']))
            is_station=j==len(points)-1
            widths.append(node_widths[i] if is_station else 1.64)
            if is_station:
                stations.append(len(route)-1)
    # Carry the wrap past the first and last room while leaving both ends open.
    route.insert(0,route[0]+(route[0]-route[1]).normalized()*2.55)
    route.append(route[-1]+(route[-1]-route[-2]).normalized()*2.05)
    times=[0,*times,data['duration']-1]
    widths=[1.60,*widths,1.76]
    distances=[0.]
    for a,b in zip(route,route[1:]):
        distances.append(distances[-1]+(b-a).length)
    end=distances[-1]
    station_u=[distances[i+1]/end for i in stations]

    def section(u):
        distance=end*max(0,min(1,u))
        i=max(0,min(len(route)-2,bisect_right(distances,distance)-1))
        length=distances[i+1]-distances[i]
        t=(distance-distances[i])/length
        a,b=route[i:i+2]
        one=(route[i+1]-route[max(0,i-1)]).normalized()*length
        two=(route[min(len(route)-1,i+2)]-route[i]).normalized()*length
        t2=t*t
        t3=t2*t
        point=(2*t3-3*t2+1)*a+(t3-2*t2+t)*one+(-2*t3+3*t2)*b+(t3-t2)*two
        point.z=a.z+t*(b.z-a.z)
        direction=(6*t2-6*t)*a+(3*t2-4*t+1)*one+(-6*t2+6*t)*b+(3*t2-2*t)*two
        direction.z=0
        side=Vector((-direction.y,direction.x,0)).normalized()
        w=widths[i]+(widths[i+1]-widths[i])*(t2*(3-2*t))
        seconds=times[i]+(times[i+1]-times[i])*t
        if 7200<=seconds<8400:
            seconds-=7200
        elif seconds<7200:
            seconds+=1200
        return point,side,w,seconds/data['duration']

    def wrap(u,v,offset=0):
        p,side,width,mix=section(u)
        loud=amp(mix,.015)
        theta=pi*(.105+.79*v)
        horizontal=cos(theta)
        arch=sin(theta)
        reach=width+.30+(.64*(loud-.45))+.33*sin(15*u+phase_bias(v))
        p+=side*(horizontal*(reach+offset) + .25*sin(22*u+2*v)*arch)
        tall=2.94+width*.45+.78*loud+.30*sin(14*u+3*v)
        p.z+=-.70+(tall+offset*.44)*arch**.87
        return p

    def phase_bias(v):
        return (v-.5)*4.8

    # One intentionally large opening near the shared threshold and smaller
    # apertures positioned from soundtrack transients on either side of the route.
    openings=[(station_u[2],.17,.033,.25),(station_u[6],.82,.034,.25),
              (station_u[4],.41,.022,.19)]
    for hit in sorted(data['hits'],key=lambda row:row['strength'],reverse=True):
        target=hit['time']
        i=max(0,min(len(times)-2,bisect_right(times,target)-1))
        u=(distances[i]+(distances[i+1]-distances[i])*(target-times[i])/max(1,times[i+1]-times[i]))/end
        if .03<u<.97 and all(abs(u-a)>.049 for a,_,_,_ in openings):
            openings.append((u,.14 if len(openings)%2 else .85,.019,.16+.03*hit['strength']))
        if len(openings)==8:
            break

    def hole(u,v):
        return any(((u-a)/r)**2+((v-b)/(h*(1+.13*sin(u*200))))**2<1 for a,b,r,h in openings)

    step=1/183
    us=[0.]
    while us[-1]<1:
        mix=section(us[-1])[3]
        us.append(min(1,us[-1]+step*(1.16-.34*amp(mix,.013,1))))
    if hybrid:
        # Partial arches alternate sides, with open intervals at the shared spaces.
        spans=[(.025,.245,.06,.75),(.335,.505,.28,.94),
               (.558,.772,.10,.78),(.858,.986,.29,.93)]
        cages=[]
        for i,(start,stop,low,high) in enumerate(spans,1):
            def panel(u,v):
                t=(u-start)/(stop-start)
                tip=sin(pi*t)
                edge_low=low+.14*(1-tip)
                edge_high=high-.10*(1-tip)
                arc=edge_low+(edge_high-edge_low)*v
                p=wrap(u,arc,.42+.64*tip)
                p.z+=.27+.32*tip
                return p
            rows=[start,*[u for u in us if start<u<stop],stop]
            cages.append(cage(f'{i:02} · Open route fold',rows,[j/19 for j in range(20)],
                              panel,lambda u,v:hole(u,low+(high-low)*v),materials[0],.012))
        scene['Open route spans']=len(spans)
    else:
        cages=[cage('01 · Main route wrap',us,[i/24 for i in range(25)],wrap,hole,materials[0],.012)]
        for i,(start,stop,shift) in enumerate(((.17,.44,.65),(.55,.81,.82)),2):
            def fold(u,v):
                feather=sin(pi*(u-start)/(stop-start))
                return wrap(u,.13+.73*v,shift+feather*.57)
            overlap=[start,*[u for u in us if start<u<stop],stop]
            cages.append(cage(f'{i:02} · Lifted lining',overlap,[j/16 for j in range(17)],
                 fold,lambda u,v:hole(u,.13+.73*v),materials[i-1],.0105))
    for obj in cages:
        obj['Guide']='Existing route through all nine turning points, including the elevated flashback.'
    # The centerline passes all original station coordinates, including both
    # z-levels of the shared threshold, with only the original guide offset.
    assert len(station_u)==9
    assert all((section(u)[0]-Vector(e['position'])).length<.091 for u,e in zip(station_u,main))
    scene['Route stations']=len(station_u)
    scene['Route length']=round(end,2)
    scene['Shell openings']=len(openings)
