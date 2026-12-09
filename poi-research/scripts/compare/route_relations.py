"""Conservative research-only route/place evidence; metric coordinates throughout."""
import math
import numpy as np
import shapely
from shapely.geometry import Point, LineString, MultiLineString
from shapely.strtree import STRtree

VERSION = 'route-place-evidence-1'
MAIN_AREA = {'PARK','SCENIC_AREA','NATURE_RESERVE','FOREST','MOUNTAIN','BEACH','ISLAND'}
MAIN_LINE = {'GREENWAY','TRAIL'}
EXCLUDED = {'OTHER','NAMED_ROAD','SETTLEMENT','ADMINISTRATIVE_AREA'}
PARAMETERS = dict(sample_step_m=20, line_tolerance_m=20, line_angle_deg=30,
                  point_candidate_m=25, main_fraction=.6, main_minimum_m=500,
                  main_continuous_m=300, passage_m=50, passage_continuous_m=30,
                  endpoint_window_m=100, endpoint_inside_m=30, original_gap_m=500)

def parts_of(g):
    return list(g.geoms) if g.geom_type == 'MultiLineString' else [g]

def longest_run(lengths, flags, groups):
    best=run=0.; previous=None
    for length,flag,group in zip(lengths,flags,groups):
        if group!=previous:run=0.
        run=run+float(length) if flag else 0.
        best=max(best,run);previous=group
    return best

class Trace:
    def __init__(self, geometry, original=False):
        self.geometry=geometry
        parts=parts_of(geometry);self.total=float(sum(p.length for p in parts))
        self.start=Point(parts[0].coords[0]);self.end=Point(parts[-1].coords[-1])
        self.pieces=[];lengths=[];groups=[];vectors=[];self.excluded_gap_m=0.
        for k,part in enumerate(parts):
            group=k*1_000_000
            cc=list(part.coords)
            for a,b in zip(cc,cc[1:]):
                a=np.asarray(a[:2]);b=np.asarray(b[:2]);length=float(np.linalg.norm(b-a))
                if length==0:continue
                if original and length>PARAMETERS['original_gap_m']:
                    self.excluded_gap_m+=length;group+=1;continue
                n=max(1,math.ceil(length/PARAMETERS['sample_step_m']))
                for i in range(n):
                    self.pieces.append(LineString([a+(b-a)*i/n,a+(b-a)*(i+1)/n]))
                    lengths.append(length/n);groups.append(group);vectors.append((b-a)/length)
        self.lengths=np.asarray(lengths);self.groups=np.asarray(groups)
        self.vectors=np.asarray(vectors).reshape((-1,2))
        self.array=np.asarray(self.pieces,dtype=object)
        self.mid=shapely.line_interpolate_point(self.array,.5,normalized=True)

def line_flags(trace, geometry):
    """Tolerance is solely a matching tolerance, never a claimed entity boundary."""
    segments=[];vectors=[]
    for part in parts_of(geometry):
        cc=list(part.coords)
        for a,b in zip(cc,cc[1:]):
            delta=np.asarray(b[:2])-np.asarray(a[:2]);length=np.linalg.norm(delta)
            if length:
                segments.append(LineString([a[:2],b[:2]]));vectors.append(delta/length)
    flags=np.zeros(len(trace.pieces),dtype=bool)
    if not segments or not len(flags):return flags
    tree=STRtree(segments)
    indices=tree.query_nearest(trace.mid,max_distance=PARAMETERS['line_tolerance_m'],all_matches=True)
    if indices.size:
        ii,jj=indices;dots=np.abs(np.sum(trace.vectors[ii]*np.asarray(vectors)[jj],axis=1))
        flags[ii[dots>=math.cos(math.radians(PARAMETERS['line_angle_deg']))]]=True
    return flags

def measure(trace, geometry):
    """Polygon lengths are exact intersections of retained pieces, not sampled membership."""
    if not trace.pieces:return dict(inside_m=0.,fraction=0.,continuous_m=0.,start_inside=False,end_inside=False,start_support_m=0.,end_support_m=0.)
    area=geometry.geom_type in {'Polygon','MultiPolygon'}
    if area:
        lengths=shapely.length(shapely.intersection(trace.array,geometry))
        # Touching/riding an area boundary supplies no evidence of being inside.
        intersections=shapely.intersection(trace.array,geometry)
        linear=np.isin(shapely.get_type_id(intersections),[1,5])
        safe=np.where(linear,intersections,LineString())
        interior=shapely.contains(geometry,shapely.line_interpolate_point(safe,.5,normalized=True))
        lengths=np.where(interior,lengths,0.)
        flags=lengths>0
    else:
        flags=line_flags(trace,geometry);lengths=trace.lengths*flags
    inside=float(sum(lengths));continuous=longest_run(lengths,flags,trace.groups)
    def support(at_end):
        piece=trace.pieces[-1 if at_end else 0]
        retained=Point(piece.coords[-1 if at_end else 0])
        if retained.distance(trace.end if at_end else trace.start)>.01:return False,0.
        if area and not geometry.contains(trace.end if at_end else trace.start):return False,0.
        if not area:
            endgroup=trace.groups[-1 if at_end else 0]
            endpoint=trace.end if at_end else trace.start
            if geometry.distance(endpoint)>PARAMETERS['line_tolerance_m']:return False,0.
        else:endgroup=trace.groups[-1 if at_end else 0]
        order=range(len(flags)-1,-1,-1) if at_end else range(len(flags));covered=window=0.
        for i in order:
            if trace.groups[i]!=endgroup:break
            take=min(float(trace.lengths[i]),PARAMETERS['endpoint_window_m']-window)
            covered+=take*(float(lengths[i])/float(trace.lengths[i]));window+=take
            if window>=PARAMETERS['endpoint_window_m']:break
        return covered>=min(PARAMETERS['endpoint_inside_m'],trace.total*.8),covered
    ss,sl=support(False);ee,el=support(True)
    return dict(inside_m=round(inside,2),fraction=round(inside/trace.total,5) if trace.total else 0.,continuous_m=round(continuous,2),start_inside=ss,end_inside=ee,start_support_m=round(sl,2),end_support_m=round(el,2))

def classify(trace, geometry, categories):
    cats=set(categories);typ=geometry.geom_type
    if typ in {'Point','MultiPoint'}:
        distance=trace.geometry.distance(geometry)
        if distance>PARAMETERS['point_candidate_m']:return []
        # A point supplies proximity only. There is no positive actual-passage relation.
        return [dict(relation='NEARBY_CANDIDATE',distance_m=round(distance,2),reason='点位邻近，尚无到达或入口证据')]
    if typ not in {'Polygon','MultiPolygon','LineString','MultiLineString'}:return []
    m=measure(trace,geometry);result=[];area=typ in {'Polygon','MultiPolygon'}
    main_type=bool(cats & (MAIN_AREA if area else MAIN_LINE))
    if main_type and m['fraction']>=PARAMETERS['main_fraction'] and m['inside_m']>=min(PARAMETERS['main_minimum_m'],trace.total*.8) and m['continuous_m']>=min(PARAMETERS['main_continuous_m'],trace.total*.5):
        result.append(dict(relation='MAIN_PLACE',**m))
    if m['start_inside']:result.append(dict(relation='START_PLACE',**m))
    if m['end_inside']:result.append(dict(relation='END_PLACE',**m))
    if m['inside_m']>=PARAMETERS['passage_m'] and m['continuous_m']>=PARAMETERS['passage_continuous_m']:
        result.append(dict(relation='PASS_THROUGH',**m))
    return result

def evidence_status(relation, original_relations, original_verified, rebuilt):
    if relation=='NEARBY_CANDIDATE':return 'PROXIMITY_ONLY'
    if not original_verified:return 'CURRENT_GEOMETRY_ONLY'
    if not rebuilt:return 'TRACE_SUPPORTED'
    return 'TRACE_SUPPORTED' if relation in original_relations else 'REBUILT_ONLY'
