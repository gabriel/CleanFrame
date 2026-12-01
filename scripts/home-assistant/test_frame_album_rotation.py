import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

spec = importlib.util.spec_from_file_location('rotation', Path(__file__).with_name('frame_album_rotation.py'))
rotation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rotation)


class RenderingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        rotation.ROOT = Path(self.temp.name)
        self.name = 'a' * 64 + '.jpg'

    def test_single_replaces_padding_and_preserves_photo(self):
        image = Image.new('RGB', (3840, 2160), '#e7e0d4')
        image.paste((100, 40, 20), (300, 0, 3540, 2160))
        image.save(rotation.ROOT / self.name, quality=100)
        output = rotation.prepare_slide({'name': self.name}, {self.name: [3, 2]})
        with Image.open(output) as result:
            distant = result.getpixel((0, 100))
            near = result.getpixel((280, 100))
            self.assertGreater(near[0], distant[0])
            self.assertGreater(distant[0], distant[1])
            self.assertLess(max(abs(a-b) for a, b in zip(result.getpixel((1920, 100)), (100, 40, 20))), 4)
        self.assertEqual(output.parent.name, 'rendered-glow-v1')

    def test_pair_uses_both_photos_for_the_glow(self):
        other = 'c' * 64 + '.jpg'
        Image.new('RGB', (3840, 2160), 'red').save(rotation.ROOT / self.name)
        Image.new('RGB', (3840, 2160), 'blue').save(rotation.ROOT / other)
        unit = {'name': 'b' * 64 + '.jpg', 'pair': [
            {'image': self.name, 'crop': [1000, 0, 2000, 2160]},
            {'image': other, 'crop': [1000, 0, 2000, 2160]},
        ]}
        with Image.open(rotation.prepare_slide(unit, {})) as result:
            left = result.getpixel((0, 1080))
            right = result.getpixel((3839, 1080))
            middle = result.getpixel((1920, 1080))
            self.assertGreater(left[0], left[2])
            self.assertGreater(right[2], right[0])
            self.assertGreater(min(middle[0], middle[2]), 0)
            self.assertGreater(result.getpixel((960, 1080))[0], 250)

    def test_render_all_uses_imported_dimensions_without_changing_playback(self):
        image = Image.new('RGB', (3840, 2160), 'black')
        image.paste((20, 160, 100), (480, 0, 3360, 2160))
        image.save(rotation.ROOT / self.name, quality=100)
        (rotation.ROOT / 'layout.json').write_text(json.dumps([
            {'name': self.name, 'source_size': [4, 3]},
        ]))
        with contextlib.redirect_stdout(io.StringIO()) as result:
            rotation.main(['render-all'])
        self.assertEqual(json.loads(result.getvalue())['slides'], 1)
        self.assertFalse((rotation.ROOT / 'rotation.json').exists())
        with Image.open(rotation.ROOT / 'rendered-glow-v1' / self.name) as rendered:
            red, green, blue = rendered.getpixel((0, 100))
            self.assertGreater(green, blue)
            self.assertGreater(blue, red)

    def test_cache_migration_preserves_position_and_new_uploads(self):
        Image.new('RGB', (3840, 2160), 'black').save(rotation.ROOT / self.name)
        (rotation.ROOT / 'layout.json').write_text(json.dumps([{'name': self.name}]))
        state_path = rotation.ROOT / 'rotation.json'
        state_path.write_text(json.dumps({
            'last': self.name, 'uploads': {self.name: 'MY_OLD'}, 'render_style': 'black-v1',
        }))
        result = io.StringIO()
        with contextlib.redirect_stdout(result):
            rotation.main(['pick'])
        self.assertEqual(json.loads(result.getvalue())['content_id'], '')
        rotation.main(['record', self.name, 'MY_NEW'])
        state = json.loads(state_path.read_text())
        self.assertEqual(state['last'], self.name)
        self.assertEqual(state['uploads'], {self.name: 'MY_NEW'})
        self.assertEqual(state['render_style'], 'glow-v1')
        result = io.StringIO()
        with contextlib.redirect_stdout(result):
            rotation.main(['pick'])
        self.assertEqual(json.loads(result.getvalue())['content_id'], 'MY_NEW')


if __name__ == '__main__':
    unittest.main()
