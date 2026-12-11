"""Reflect motion at the bounds of the visible coordinate space."""


def advance_axis(position, velocity, elapsed, limit):
    if limit <= 0:
        return 0.0, 0.0
    position += velocity * elapsed
    while position < 0 or position > limit:
        if position < 0:
            position = -position
            velocity = abs(velocity)
        elif position > limit:
            position = 2 * limit - position
            velocity = -abs(velocity)
    if position == 0:
        velocity = abs(velocity)
    elif position == limit:
        velocity = -abs(velocity)
    return position, velocity
