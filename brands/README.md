# Brand assets for the Home Assistant brands repository

Home Assistant and HACS fetch integration icons from
https://github.com/home-assistant/brands, not from the integration itself.
To get the icon shown, open a pull request there that adds these files under
`custom_integrations/midea_mthermal/`:

| File | Size |
|---|---|
| `icon.png` | 256 x 256 |
| `icon@2x.png` | 512 x 512 |
| `logo.png` | 512 x 256 |
| `logo@2x.png` | 1024 x 512 |

The artwork is a neutral heat-pump glyph (no Midea trademark), generated with
Pillow; regenerate it from `tools/make_brand_icons.py` if you change the design.
