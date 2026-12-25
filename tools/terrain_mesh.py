"""Piecewise planar terrain, shared by Blender and the data pipeline."""


def sample(heights, centers, u, v):
    i = max(0, min(len(heights[0])-2, int(u)))
    j = max(0, min(len(heights)-2, int(v)))
    a, b = max(0, min(1, u-i)), max(0, min(1, v-j))
    sw, se = heights[j][i:i+2]
    nw, ne = heights[j+1][i:i+2]
    z = (1-max(a,b))*sw + min(a,b)*ne + max(a-b,0)*se + max(b-a,0)*nw
    if centers is not None and centers[j][i] is not None:
        z += (2*centers[j][i]-sw-ne) * min(a,b,1-a,1-b)
    return float(z)
