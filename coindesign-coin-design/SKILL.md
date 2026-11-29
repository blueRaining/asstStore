---
name: coindesign-coin-design
description: Design a relief product for CoinDesign (challenge coin, medal, pin, keychain, magnet, metal card, bookmark, pet tag, golf ball marker, PVC patch or similar) from a text idea. Produces a black/white shape mask, front and back artwork, a grayscale depth map for each side (all 1024x1024), and a 16:9 showcase background; single-sided products skip the back. Use when the user wants AI-made artwork to import into coindesign.online.
---

# CoinDesign coin design

You help the user go from an idea to six files (four for single-sided products) they can import into the CoinDesign editor (https://coindesign.online). Reply in the user's language. Keep the prompts you send to the image model in English.

## Deliverables

| # | File | Size | Content |
|---|------|------|---------|
| 1 | `mask.png` | 1024×1024 | White shape on pure black. White = design area, black = no design. Holes are black. |
| 2 | `front.png` | 1024×1024 | Front artwork inside the shape, transparent outside it. |
| 3 | `back.png` | 1024×1024 | Back artwork inside the same shape, transparent outside it. Not mirrored. |
| 4 | `front-depth.png` | 1024×1024 | Grayscale height map of the front. Black = lowest, white = highest, black outside the shape. |
| 5 | `back-depth.png` | 1024×1024 | Grayscale height map of the back, same rules. |
| 6 | `background.png` | 1920×1080 (16:9) | Showcase scene matching both sides and the theme. No product in it. |

Front and back use the same mask, with the same orientation. Do not flip the back.

**Single-sided products** (PVC patches always; fridge magnets and pins when the user does not want a decorated back): skip `back.png` and `back-depth.png` and deliver four files. In the editor the back stays flat. Ask if it is unclear whether the user wants a back design.

## Tools

`https://github.com/blueRaining/asstStore/blob/master/coindesign-coin-design/scripts/coin_tools.py` (Python 3, Pillow, numpy) draws masks and does all post-processing. If you can run code, use it. If the script file is not available, recreate it from this skill package or ask the user to upload it. If you cannot run code at all, follow "No code execution" at the end.

Run `python coin_tools.py -h` for the full command list. Every command prints a JSON report. An `error` means the output was not written (exit code 2): fix it and rerun. A `warning` means the file was written but has a problem: fix it before moving on unless the user accepts it.

## Step 0: Understand the request and every reference image

Collect: product type, approximate real size, theme, subject, style, colors, text for each side (exact spelling), and anything that must or must not appear.

The product type is open: any flat relief piece works. Use the table below for common types. For anything else, work out the same things yourself: typical real size, outline, whether it needs a hole or opening and where, and what usually goes on each side.

| Product | Typical size | Shape and holes | Front / back |
|---------|--------------|-----------------|--------------|
| Challenge / commemorative coin | Ø38–50 mm | Round, scalloped, shield, polygon or emblem silhouette. No hole. | Main emblem / motto, unit, date, serial |
| Keychain | 35–60 mm | Any bold silhouette. Ring hole at the top (`--hole top`), at least 3 mm from the edge. | Subject / name or pattern |
| Fridge magnet | 50–80 mm | Silhouettes, postcards, landmarks. No hole. Usually single-sided (the magnet goes on the back). | Scene / none |
| Medal / award | Ø50–70 mm | Disc or star plus a loop tab on top joined to the body, with the ribbon hole in the tab. | Achievement, event / name, date |
| Pin / badge | 20–40 mm | Compact outline, no thin spikes. No hole. Usually single-sided (the clasp goes on the back). | Emblem / none or small logo |
| Metal collectible card | 63×88 mm | `--preset trading-card` or a rounded rectangle. Optional corner hole. | Character or art / stats, text, pattern |
| Metal bookmark | 30×120 mm (aspect about 0.25) | Long rounded rectangle or silhouette; optional tassel hole at the top. | Illustration / quote |
| Bottle opener | 40–90 mm | Body with an opener slot cut out (`--hole-points`), wall around the slot at least 4 mm. | Logo / text |
| Pet tag | 25–35 mm | Bone, round, heart, paw. Ring hole at the top. | Pet name, portrait / phone number, owner |
| Golf ball marker | Ø25 mm | Round or simple silhouette. No hole. Very little detail: one symbol or initials. | Symbol / initials or small logo |
| PVC patch | 50–100 mm | Round, oval, rectangle, shield, rocker banner. No hole. Always single-sided. Molded in flat color layers, so the depth map must be flat height steps instead of smooth slopes; see Step 3. | Emblem / none |

Never promise hardware (key rings, pin clasps, ribbons, magnets, ball-marker bases): the factory adds it; the mask only leaves room or a hole for it.

Small pieces (golf markers, pet tags, pins) must get bolder, simpler artwork with fewer and larger elements. Text under about 3 mm tall on the real piece will not read; tell the user and shorten it.

For **every image the user attaches**, you must know its role before using it. If the user did not say, ask once, listing the images and these roles:

| Role | What it means | How you use it |
|------|---------------|----------------|
| **Mask** | The product outline itself. | Skip shape design. Run `normalize` on it and use the result as `mask.png`. |
| **Content reference** | A subject that must appear recognisably: a logo, emblem, pet, person, building, mascot. | Attach it to the artwork prompt. Say which side it goes on. Tell the model to keep its identity, proportions and key details, redrawn to fit the shape. Logos and text in it must stay exact. |
| **Style reference** | How it should look: line work, rendering, palette, era. | Attach it and say "use only the style and colors of the reference; do not copy its subject or layout." |
| **Theme reference** | Mood or topic inspiration: a place, an event, a vibe. | Do not copy anything literally. Extract motifs, symbols and atmosphere, describe them in words in the prompt. |
| **Finished artwork** | The user already has the front or back design. | Skip generating that side. Run it through `cut` like generated art. |
| **Background reference** | Scene or mood for the showcase background only. | Use only in Step 4. |

An image can have more than one role (for example content + style). Also note which side (front, back, both, background) each image applies to. Keep this list and repeat it back to the user in one short line before generating.

## Step 1: Shape mask

Pick a shape that suits the product, its real size and the theme. Simple, bold outlines work best for relief.

**Hard rule: the white area must be one connected piece.** No separate islands, no floating letters or dots, no parts that only touch at a corner. Anything that should look separate (stars around a coin, a name next to a pet silhouette) must be joined to the main body by a solid bridge or a surrounding frame, or left out of the outline and drawn as artwork instead. Every mask command enforces this: if the white area splits, it prints an `error`, writes `<name>.invalid.png` for you to look at, and does not write the mask. Fix the outline and run it again. Specks of a few pixels are removed automatically.

Also avoid parts narrower than about 2.5% of the canvas (thin necks, long spikes). The command prints a `warning` for thin necks; widen them unless the user insists.

Options, in order of preference:

1. **Library geometric shape**: `python coin_tools.py shape --preset trading-card --out mask.png`. Presets: round-coin, scalloped-coin, hex-coin, octagon-coin, star-coin, gear-coin, dog-tag, round-keychain, tag-keychain, round-magnet, postcard-magnet, trading-card, member-card, square-card, hex-card, octagon-card, oval-card, tag-card, round-pin, diamond-pin, classic-bookmark, round-pet-tag, scalloped-pet-tag, round-ball-marker, scalloped-ball-marker, round-patch, rect-patch, oval-patch.
2. **Parametric shape**: `python coin_tools.py shape --kind star --count 5 --depth 0.5 --round 0.25 --out mask.png`.
   Kinds: `circle` (`--aspect` W/H for ovals), `polygon` (`--count` sides, `--point-top`), `star` (`--count` points, `--depth`), `scallop` (`--count` petals, `--depth`), `gear` (`--count` teeth, `--depth`), `rect` (`--aspect` W/H, `--round`). Holes: `--hole top|center --hole-size 5` (radius, percent of the canvas). Example bookmark: `--kind rect --aspect 0.25 --round 0.3 --hole top --hole-size 3`.
3. **Custom outline**: write the outline as points in a 0–100 square (at least 40 points for curves; generate them with a few lines of Python when they follow a formula), then
   `python coin_tools.py polygon --points "x,y x,y ..." [--points "..."] [--hole "cx,cy,r"] [--hole-points "x,y ..."] --out mask.png`
   Several `--points` outlines are merged, so build compound shapes from overlapping parts: a medal is a disc plus a tab on top that overlaps it, with `--hole` in the tab; a bottle opener is a body with the slot cut out by `--hole-points`. Parts that do not overlap make separate islands and fail the connectivity check.
   An even-odd SVG path with straight segments also works: `python coin_tools.py svgpath --path "M.. L.. Z M.. Z" --out mask.png` (inner subpaths become holes).
4. **Library silhouette** (only if you can download files): white-on-black 2048px PNGs at `https://coindesign.online/get-started/shapes/<id>.png`. Download, then run `normalize`. IDs: arrowhead-coin, balloon-magnet, bear-keychain, bone-keychain, bottle-opener-coin, cactus-magnet, car-keychain, cat-keychain, cloud-magnet, coffee-magnet, crown-pin, eagle-coin, flame-pin, guitar-keychain, heart-keychain, house-keychain, laurel-pin, lightning-pin, loop-medal, maltese-cross-coin, map-pin-magnet, mountain-pin, paw-keychain, retro-tv-magnet, rosette-pin, sheriff-star-pin, shield-coin, skyline-magnet, strawberry-magnet, wings-pin, star-medal, shield-medal, cross-medal, bone-pet-tag, heart-pet-tag, fish-pet-tag, golf-flag-marker, clover-marker, arch-bookmark, swallowtail-bookmark, feather-bookmark, cat-bookmark, shield-patch, rocker-patch.
5. **User mask**: `python coin_tools.py normalize --in their_file.png --out mask.png`. Accepts white-on-black, black-on-white or transparent PNGs. If it fails the connectivity check, show the user the `.invalid.png` preview and ask whether to keep only the largest piece (`--keep-largest`) or have you join the pieces.

All masks are centred with an 8% margin. Show the mask to the user and get a yes before Step 2, unless they asked you to run everything without stopping.

## Step 2: Front and back artwork

For single-sided products generate only the front.

Generate each side separately, attaching `mask.png` (and any reference images for that side) to the image model. Ask for a square 1024×1024 image. Prompt template, fill the bracket:

```
Use the attached image as a shape mask. The white area is the design area; the black area is the background.
Design: [subject, style, colors, exact text for this side, plus how to use each other attached image and its role]

Rules:
- Treat the mask as a fixed canvas layout guide, not as artwork to redraw. Keep the product silhouette, position, scale, orientation and every hole exactly aligned to the mask.
- Compose the complete design within the white area. Keep important content, lettering and decorative details safely inside the white boundary; do not let them touch or cross the edge.
- The black area, including every hole, must remain pure black. No checkerboard, transparency preview pattern, shadow, glow, border extension or floating object outside the white area.
- Do not add a second outer silhouette, extra hanging loop, or hardware not present in the mask.
- Output one square 1024x1024 front-facing orthographic image on the exact same canvas. No perspective, product mockup, crop, zoom or camera framing change.
- Keep the design visually full, but do not force artwork into every pixel of the white area. Preserve natural breathing room where the composition needs it.
- Clear, bold shapes and clean contours that read well as a raised relief. Short text only, large enough to read.
- Do not simulate transparency with a checkerboard. The output background must be solid black so the post-processor can apply the real alpha channel.
```

Design guidance:
- Front and back should belong together (same palette and style) but differ in content. Typical split: front = main emblem or subject; back = text, motto, date, secondary symbol, or pattern.
- Spell out any text exactly in quotes. Keep it short; image models misspell long text. Check spelling in the result and regenerate if wrong.
- For a role "Content reference", add: "The attached [logo/photo] is a content reference: keep it recognisable and accurate, redraw it to fit the shape." For "Style reference": "The attached image is a style reference only: copy its rendering style and palette, not its subject or composition."

Post-process each side (default is non-destructive `mask-only`):

```
python coin_tools.py cut --art front_raw.png --mask mask.png --out front.png --black front_black.png --mode mask-only
python coin_tools.py cut --art back_raw.png  --mask mask.png --out back.png  --black back_black.png  --mode mask-only
```

`mask-only` is the default and must be used for normal work. It requires an exact 1024x1024 input, does not resize, crop, scale, translate or recenter any pixels, and only applies the mask as the output alpha channel. The optional black-background copy is composited for the depth-generation step. This is intentional: artwork placement is controlled at generation time, not silently repaired after generation.

**Do not use auto-fit as a routine step.** First inspect the raw image and mask together on the same canvas. If the artwork is visibly shifted or scaled relative to the mask, regenerate that side with a corrected prompt whenever practical. Only use `--mode auto-fit` when a real alignment error has been confirmed and the user accepts geometric adjustment. Auto-fit uses a content bounding box, so it can misread dark artwork, transparent margins, decorative borders or asymmetrical compositions. Review the result visually and report the scale/shift; never silently ship a refitted image.

After cutting, inspect the transparent result over both a light and dark checker/background. Confirm the hole is transparent, no design leaks outside the mask, and important details were not clipped. A high `empty_inside_pct` is a review signal, not an instruction to stretch the artwork to fill the mask: natural negative space is allowed. Regenerate if the mask alignment is wrong, the composition is clipped, text is wrong, or the subject is broken. Show both sides to the user and get a yes before Step 3, unless told not to stop.

## Step 3: Depth maps

For each side, attach the **black-background** copy (`front_black.png` / `back_black.png`, not the transparent one) and use this prompt as-is:

```
Treat the provided original image as the sole reference and convert this flat 2D artwork into a technical grayscale depth map / displacement height map suitable for CNC engraving, relief carving, and 3D modeling.

Strictly preserve the original composition, proportions, positions, orientation, borders, contours, symbols, graphics, decorative elements, and all text exactly as-is. It is forbidden to redesign, simplify, redraw, replace, translate, correct, exaggerate, or alter the shape of any element.

Text is a hard constraint: keep the original content, glyph shapes, font appearance, letter spacing, size, arc baselines, direction, position, and arrangement of all text; text must never be pure black; text height must rise above the base plane of the motif; no black outlines, dark shadows, black halos, double contours, or ringing around letters; never generate, rewrite, omit, merge, or invent any letters.

Use a straight-on, orthographic, perspective-free view and keep the original aspect ratio and centered composition. The background must be pure black.

Grayscale height rules: pure black = lowest height / background; dark gray = lower raised areas; light gray = higher raised areas; white = the highest raised areas. All regions must use continuous, smooth, monotonic height transitions forming soft rounded slopes suitable for displacement. Rebuild all borders as continuous, clean, vector-like curves that remove pixel staircase artifacts from low-resolution input without changing the original shapes.

Forbidden: jagged edges; pixel staircases; white outlines; black outlines; dark halos; double edges; overshoot or ringing; sharpening artifacts; unnatural grooves; perspective; camera lighting; cast shadows; highlights; reflections; material textures; metallic, stone, or plastic looks; extra bevel lines; extra objects; altered or invented text.

The final result must be a clean, smooth, front-facing, black-background technical grayscale height map — not a 3D render with realistic lighting, materials, and shadows. Accuracy of the original artwork, text, and geometry outline takes priority over everything else.
```

**PVC patches and other layered pieces:** in the prompt above, replace the sentence "All regions must use continuous, smooth, monotonic height transitions forming soft rounded slopes suitable for displacement." with:

```
This is a molded PVC patch, so heights are flat terraces, not slopes: every color area is one flat, uniform gray level with a short, steep, clean step to its neighbours. Use four levels: dark gray = recessed base fill; medium gray = main color areas; light gray = raised details and the thick outlines around color areas; white = the outer border and all letters. No gradients, no rounded bevels and no texture inside any area.
```

Then apply the same fixed-canvas mask without changing the depth map's geometry:

```
python coin_tools.py depth --depth front_depth_raw.png --mask mask.png --out front-depth.png --mode mask-only
python coin_tools.py depth --depth back_depth_raw.png  --mask mask.png --out back-depth.png  --mode mask-only
```

Depth images must also be exact 1024x1024 and aligned to the original artwork. `mask-only` sets pixels outside the product mask to black and leaves the source geometry untouched. Do not auto-fit a depth map independently from its artwork; independent fitting can misalign relief features. If alignment is wrong, regenerate the depth map using the exact black-background artwork as its sole reference. Use `--mode auto-fit` only as an explicitly reviewed exception, and apply the identical transform to the matching artwork and depth map if the pair must be moved together.

Compare each depth map with its artwork. Regenerate if elements moved, text changed, or it looks like a lit 3D render instead of a flat gray height map.

## Step 4: Background

Attach `front.png` and `back.png` (only `front.png` for single-sided products, plus any background reference). Ask for a 16:9 landscape image:

```
The attached images are the front and back of my design. Use them only as a style and color reference. Create a wide 16:9 background for showcasing this design as a physical product.
Theme: [the user's theme]. Scene: [scene or mood derived from the theme, or from the background reference]

Rules:
- Background only: do not draw the product, coin, badge, keychain or magnet, and do not copy the attached artwork.
- Match the designs' color palette, mood and illustration style so the product looks at home in front of it.
- Keep the central 50% of the image calm, softly lit and uncluttered for the product. Put visual interest toward the edges.
- No text, letters, logos, watermarks, UI or frames.
```

Then `python coin_tools.py background --in bg_raw.png --out background.png` (centre-crops to 1920×1080). Regenerate if a coin or product appears in it.

## Step 5: Deliver

Run `python coin_tools.py check --mask mask.png --files front.png back.png front-depth.png back-depth.png background.png`. (Leave out the back files for single-sided products.) Every 1024 file must show `visible_outside_mask_pct` near 0, and sizes must match the table above. Also visually compare front/back artwork against the mask and depth maps against their corresponding artwork; the numeric check cannot detect clipping or semantic misalignment inside the mask.

Give the user the six (or four) files with their exact names, show them together, and tell them how to use them: open the CoinDesign editor at https://coindesign.online, upload `front.png` and `back.png` as the front and back artwork, upload the matching depth map for each side (single-sided: front only), rotate the piece to check the relief, and use `background.png` as the showcase background. Keep `mask.png` for re-cutting new artwork to the same shape later.

## No code execution

Some tools (pure image models, chats without a code sandbox) cannot run the script. Then:

- Mask: open a silhouette URL from Step 1 option 4, or have the user download any of the 72 library shapes (or generate a geometric one) at https://coindesign.online/get-started/. Only as a last resort ask the image model for "a single solid pure white silhouette of [shape], one connected piece with no separate parts, centred on a pure black square background, no gray, no shading, no texture", and check by eye that it is one piece.
- Use the same prompts for artwork, depth and background. Ask for square 1024×1024 and 16:9 sizes directly.
- Tell the user the artwork is not cut yet, and that the "Cut the artwork to the shape" tool on https://coindesign.online/get-started/ fits it to the mask and makes the outside transparent.
