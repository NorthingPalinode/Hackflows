"""Geometry shared verbatim by the local camera and the temporary PineaCam worker.
All coordinates are relative to the current frame. There is no identity matching.
"""
from collections import Counter

HOLD = 3.0
INVITE = 26.0
ACTION = 20.0
MAX_BOOTH = 56.0


def split_party(boxes):
    """Return left-to-right foreground participants and excluded faces."""
    usable = [b for b in boxes if b[2] > 0 and b[3] > 0]
    near = [b for b in usable if .08 <= b[0] <= .92 and .09 < b[1] < .88
            and b[2] >= .050 and b[3] >= .089]
    size = max((b[3] for b in near), default=0)
    near = sorted((b for b in near if b[3] >= size*.61), key=lambda b:b[0])
    # A person standing alone at the side of the line isn't the visitor.
    if near and not (.27 <= (near[0][0]+near[-1][0])*.5 <= .73):
        near = []
    return near, [b for b in usable if b not in near]


def attendance(frames):
    counts = Counter(len(split_party(f)[0]) for f in frames)
    if not counts:
        return 0
    count, support = counts.most_common(1)[0]
    return count if 1<=count<=3 and support>=max(3,len(frames)*.6) else 0


def same_group(a, b):
    return (len(a)==len(b) and all(abs(x[0]-y[0])<max(.065,x[2]*.68)
            and abs(x[1]-y[1])<max(.090,x[3]*.59)
            and .62 < y[3]/x[3] < 1.58 for x,y in zip(a,b)))


def hands_to_faces(faces, hands):
    """Match a V held beside a cheek to one nearby slot at most.
    Ambiguous signs between two close faces wait for the visitor to move closer.
    """
    present = set()
    for x,y in hands:
        candidates=[]
        for i,(cx,cy,w,h) in enumerate(faces):
            dx = abs(x-cx)
            dy = abs(y-cy)
            if dx <= min(.235,w*1.78) and dy <= min(.33,h*1.60):
                candidates.append(((dx/max(.052,w))**2 + .54*(dy/max(.1,h))**2,i))
        candidates.sort()
        if not candidates:
            continue
        if len(candidates)>1 and candidates[1][0] - candidates[0][0] < .18:
            continue
        present.add(candidates[0][1])
    return present


def privacy_masks(bystanders):
    result=[]
    for cx,cy,w,h in bystanders:
        left,right = max(0.,cx-w*.95),min(1.,cx+w*.95)
        top,bottom = max(0.,cy-h*1.02),min(1.,cy+h*.86)
        result.append((left,top,right-left,bottom-top))
    return result


class Booth:
    """A single held peace sign is enough to authorize the group portrait.

    The other people remain in the frame, but they do not have to repeat the
    gesture. The group is still rechecked whenever faces or bystanders change.
    """
    def __init__(self):
        self.started = self.last = self.approved = None
        self.slots = []
        self.since = []
        self.checked = []
        self.occluded = []
        self.background = []
        self.spectators = []
        self.had_live = False
        self.progress = ()
        self.deadline = None

    def reset(self, faces):
        self.slots = faces
        self.approved = None
        self.since = [None]*len(faces)
        self.checked = [False]*len(faces)
        self.occluded = [None]*len(faces)
        self.progress = tuple(0 for _ in faces)

    def feed(self, boxes, signs, now):
        if self.started is None:
            self.started = now
            self.deadline = now + INVITE
        if now-self.started>=MAX_BOOTH or now>self.deadline:
            return "timeout"
        faces, others = split_party(boxes)
        background = privacy_masks(others)
        if len(faces)>3:
            self.reset([])
            return "crowd"
        if not faces:
            self.reset([])
            return "center"
        previous = self.last
        changed = (not same_group(self.slots, faces) or previous is None or now-previous>.45)
        self.last = now
        # Never keep a live frame when an excluded face has appeared, moved out of
        # its mask or disappeared from detection. Reconfirm before streaming again.
        others = sorted(others, key=lambda face:face[0])
        if self.approved is not None and not same_group(self.spectators, others):
            changed = True
        self.spectators = others
        self.background = background
        if changed:
            self.reset(faces)
            if self.had_live:
                self.deadline = max(self.deadline, now+10.)
        self.slots = faces
        if self.approved is not None:
            return "live"
        present = hands_to_faces(faces, signs)
        for i in range(len(faces)):
            if self.checked[i]:
                continue
            if i in present:
                if self.since[i] is None:
                    self.since[i] = now
                    self.deadline = max(self.deadline, now+HOLD+.6)
                elif self.occluded[i] is not None:
                    # Pause the clock for a single missed sample. A sustained
                    # absence resets it even if the next frame arrived late.
                    if now-self.occluded[i] > .29:
                        self.since[i] = now
                        self.deadline = max(self.deadline, now+HOLD+.6)
                    else:
                        self.since[i] += now-self.occluded[i]
                self.occluded[i] = None
                self.checked[i] = now-self.since[i] >= HOLD
            elif self.since[i] is not None:
                if self.occluded[i] is None:
                    self.occluded[i] = previous
                if now-self.occluded[i] > .29:
                    self.since[i] = None
                    self.occluded[i] = None
        self.progress = tuple(100 if self.checked[i] else
            min(99,int(100*((now if self.occluded[i] is None else self.occluded[i])-s)/HOLD)) if s is not None else 0
            for i,s in enumerate(self.since))
        if any(self.checked):
            self.approved = now
            self.had_live = True
            self.deadline = now+17.
            return "live"
        return "consenting" if any(self.progress) or present else "ready"
