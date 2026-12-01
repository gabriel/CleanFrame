import json
import math
import os
from PIL import Image, ImageFilter
from pathlib import Path
import re
import sys
import tempfile


ROOT = Path(os.environ.get('FRAME_ALBUM_ROOT', '/media/frame-album'))
RENDER_STYLE = 'glow-v1'
WIDTH, HEIGHT = 3840, 2160
GLOW_WIDTH, GLOW_HEIGHT = 160, 90
PHOTO = re.compile(r'[a-f0-9]{64}\.jpg')
CONTENT = re.compile(r'MY_[A-Z0-9_-]+')


def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(path, value):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as target:
        json.dump(value, target)
        pending = Path(target.name)
    pending.replace(path)


def make_glow(photos):
    """Extend the nearest photo's edge colors into a small, blurred backdrop."""
    samples = [(photo.resize((16, 24), Image.Resampling.BOX).load(), x, y,
                photo.width, photo.height) for photo, x, y in photos]
    pixels = []
    for row in range(GLOW_HEIGHT):
        y = (row + .5) * HEIGHT / GLOW_HEIGHT
        for column in range(GLOW_WIDTH):
            x = (column + .5) * WIDTH / GLOW_WIDTH
            sample, left, top, width, height = samples[0 if x < WIDTH / 2 else -1]
            dx, dy = x - left, y - top
            sample_x = max(0, min(15, math.floor(16 * dx / width)))
            sample_y = max(0, min(23, math.floor(24 * dy / height)))
            distance = math.hypot(max(-dx, dx - width, 0), max(-dy, dy - height, 0))
            strength = .16 + .68 * math.exp(-distance / 480)
            pixels.append(tuple(round(channel * strength) for channel in sample[sample_x, sample_y]))

    glow = Image.new('RGB', (GLOW_WIDTH, GLOW_HEIGHT))
    glow.putdata(pixels)
    return glow.filter(ImageFilter.GaussianBlur(5)).resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)


def prepare_slide(unit, sizes):
    name = unit['name']
    pair = unit.get('pair')
    if not PHOTO.fullmatch(name):
        raise ValueError('Slide filename is invalid.')
    rendered = ROOT / ('rendered-' + RENDER_STYLE)
    rendered.mkdir(mode=0o700, exist_ok=True)
    output = rendered / name
    if output.is_file():
        return output
    if pair is not None and len(pair) != 2:
        raise ValueError('A portrait slide must contain two photos.')
    photos = []
    if pair is None:
        # Existing exports have padding baked in. Recover only the photo region
        # from its original dimensions; never replace matching pixels in a photo.
        size = unit.get('source_size', sizes.get(name))
        with Image.open(ROOT / name) as original:
            if original.size != (WIDTH, HEIGHT):
                raise ValueError('A normalized slide must be 3840 by 2160.')
            if size:
                width, height = size
                if width <= 0 or height <= 0:
                    raise ValueError('Source dimensions must be positive.')
                scale = min(WIDTH / width, HEIGHT / height)
                w, h = (math.floor(value * scale + .5) for value in size)
                left = math.floor((WIDTH - w) / 2 + .5)
                top = HEIGHT - math.floor((HEIGHT - h) / 2 + .5) - h
                photo = original.crop((left, top, left + w, top + h)).convert('RGB')
            else:
                # Legacy slides without dimensions may have real dark edges.
                photo, left, top = original.convert('RGB'), 0, 0
            photos.append((photo, left, top))
    for index, member in enumerate(pair or []):
        if not PHOTO.fullmatch(member['image']):
            raise ValueError('Portrait filename is invalid.')
        left, top, right, bottom = member['crop']
        if not (0 <= left < right <= WIDTH and 0 <= top < bottom <= HEIGHT):
            raise ValueError('Portrait crop is outside the source image.')
        with Image.open(ROOT / member['image']) as original:
            photo = original.crop((left, top, right, bottom)).convert('RGB')
        photo.thumbnail((1824, 2064), Image.Resampling.LANCZOS)
        x = WIDTH * (1 + 2 * index) // 4 - photo.width // 2
        photos.append((photo, x, (HEIGHT - photo.height) // 2))
    if len(photos) == 1 and photos[0][0].size == (WIDTH, HEIGHT):
        canvas = photos[0][0]
    else:
        canvas = make_glow(photos)
        for photo, x, y in photos:
            canvas.paste(photo, (x, y))
    with tempfile.NamedTemporaryFile(dir=rendered, suffix='.jpg', delete=False) as pending:
        canvas.save(pending, format='JPEG', quality=88, subsampling=0)
        name = Path(pending.name)
    name.replace(output)
    return output


def main(args):
    units = load(ROOT / 'layout.json', [])
    album = [unit['name'] for unit in units]
    if any(not isinstance(name, str) or not PHOTO.fullmatch(name) for name in album):
        raise ValueError('The album index contains an invalid filename.')
    action, *values = args
    if action == 'render-all' and not values:
        sizes = load(ROOT / 'sizes.json', {})
        for unit in units:
            prepare_slide(unit, sizes)
        print(json.dumps({'slides': len(units), 'render_style': RENDER_STYLE}))
        return
    state_path = ROOT / 'rotation.json'
    state = load(state_path, {'last': None, 'uploads': {}})
    if state.get('render_style') != RENDER_STYLE:
        # Old TV content IDs reference the previous render style. Keep the rotation
        # position, but re-upload each slide once with the new rendering.
        state['uploads'] = {}
        state['render_style'] = RENDER_STYLE
    if action == 'pick':
        if not album:
            print('{}')
            return
        start = (album.index(state['last']) + 1) % len(album) if state['last'] in album else 0
        name = album[start]
        path = prepare_slide(units[start], load(ROOT / 'sizes.json', {}))
        if not path.is_file():
            raise ValueError('The selected album slide is missing.')
        print(json.dumps({'name': name, 'path': str(path), 'content_id': state['uploads'].get(name, '')}))
        return

    name, *rest = values
    if name not in album:
        raise ValueError('The photo is outside the album index.')
    if action == 'record' and len(rest) == 1 and CONTENT.fullmatch(rest[0]):
        state['uploads'][name] = rest[0]
    elif action == 'advance' and not rest and name in state['uploads']:
        state['last'] = name
    else:
        raise ValueError('Invalid rotation operation.')
    save(state_path, state)


if __name__ == '__main__':
    main(sys.argv[1:])
