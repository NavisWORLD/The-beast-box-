"""Post-Adam aggregate support projection within the existing displacement ball."""
import math

def conflict_multiplier(dot, grad_sq):
    if not (math.isfinite(dot) and math.isfinite(grad_sq)) or grad_sq<0:
        raise ValueError("nonfinite or negative gradient")
    return max(0.,dot)/grad_sq if grad_sq>1e-24 else 0.

def segment_scale(offset_sq, offset_dot, delta_sq, radius):
    """Largest alpha in [0,1] with ||offset + alpha delta|| <= radius.
    Uses a stable quadratic root, with tiny boundary roundoff tolerated.
    """
    if not all(map(math.isfinite,(offset_sq,offset_dot,delta_sq,radius))) or min(offset_sq,delta_sq,radius)<0:
        raise ValueError("invalid trust-ball geometry")
    c=min(0.,offset_sq-radius*radius); a=delta_sq; b=2.*offset_dot
    if a==0 or a+b+c<=0:return 1.
    root=math.sqrt(max(0.,b*b-4.*a*c))
    alpha=(-2.*c)/(b+root) if b>=0 and b+root>0 else (-b+root)/(2.*a)
    return max(0.,min(1.,alpha))
