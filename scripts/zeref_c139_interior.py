"""C139 isolated follow-up. No route to recovery, promotion, or serving."""
import torch


def retract(direction, normals):
    """Use a finite inward derivative at the active boundary.

    A constant 1e-6 slope times the minimum 2^-12 backtrack is
    2.44e-10, smaller than a float32 ulp near .025. Target a
    fraction of the actual limit. Always recheck nonlinear KL.
    """
    count = 0
    for _ in range(8):
        for normal, limit, now in normals:
            size = normal.square().sum().item()
            dot = torch.dot(normal, direction).item()
            target = .60 * limit - now
            if size > 1e-16 and dot > target:
                direction = direction - ((dot - target) / size) * normal
                count += 1
    return direction, count


def finite_step(mean, peak, mean_limit, peak_limit):
    # Reserve numerical room INSIDE the caps, regardless of step scale.
    return 0 <= mean <= mean_limit * .999 and 0 <= peak <= peak_limit * .999


def balance_loss(ce, labels):
    # Smooth worst-source risk, average over distinct sources, not tokens.
    values = torch.stack([ce[[i for i, k in enumerate(labels) if k == name]].mean()
                          for name in sorted(set(labels))])
    return (values.mean() + torch.logsumexp(values, 0) - values.new_tensor(len(values)).log()) / 2
