# Partner Bot · Character design specification
## First collection • Ten inhabitants of a cube

A good first encounter is opening the dashboard and finding that the little ceramic kiln in the corner has lifted one eyelid to see who arrived. It can hold that pose for thirty seconds. It already feels alive.

The design premise is **an object with a private life**. Give each companion a material you can imagine touching, a way of seeing that belongs to that material, and one place where light escapes. The user should recognise their bot asleep, unlit, in a lineup. When it wakes, its timing should confirm the identification. Character identity travels with the user's agent across the web client, Android app, and any compact presence view. Any character can represent any agent role.

### Family proportions and reading distance

- **Volume.** Author inside a 1 × 1 × 1 local-space cube. Origin is the bottom centre, Y points up, +Z faces the viewer. In this document, left and right refer to the viewer. Dimensions are fractions of the cube edge. The rest shape should occupy 0.86–0.96 of each axis. Reserve the remaining space for motion. Recesses, chamfers, open corners and negative space create ten different outlines within this envelope. All parts stay inside it throughout their clips.
- **Face.** Two eyes, one dominant gesture and a little asymmetry. Both eyes must resolve from the front and from a shallow three-quarter view. Put personality into the aperture, spacing, gaze and timing. Give the face room to sit still. The sole animated source of coloured emission is the status feature. An eye can have a painted reflection, a dark pupil or a mechanical shutter.
- **Finish.** Design these as adult desk objects. Concentrate detail where a person would touch the material or where two parts meet. A chipped glaze edge, a selvedge or one polished tooth tells us more than evenly distributed scratches. Omit logos, lettering and facial decals unless the character sheet explicitly calls for a graphic surface.
- **Status.** Each sheet specifies an unpowered appearance, a default tint for art direction, a physical light path and a response to one test pulse. Colour, brightness and timing belong to the platform later. All ten must support off, steady and modulated input, including a static reduced-motion rendering. The sample pulse in this document is an audition for the optics and carries no operational meaning.
- **Scale.** Design for three readings. At 256 px, construction and tactile finishes are visible. At 64 px, eyes and lamp are distinct. At 32 px, preserve the identifying contour, eye pair and one connected or clearly grouped light shape. Art-direct a portrait for that size whenever the full model loses clarity.

### Cast index

| Character | Recognise it unlit by | Where the light lives |
|---|---|---|
| Kiln | Chipped porcelain hood and a sleepy unequal squint | A triangular kiln spyhole |
| Spool | Two unequal tape reels in a cutaway case | The recorded edge of a moving tape |
| Pleat | A folded corner and oblique ink-dark eyes | The underside of a single lifted fold |
| Brine | Two pressure ports and a deep rubber collar | A captive bubble in a top-front sight glass |
| Selvedge | A woven bolster with two embroidered crescent eyes | One oversized return stitch |
| Tally | Two ivory split-flap eyes in a square timetable case | The stepped edge of a projecting index tab |
| Rook | Three blunt battlements and eyes tucked into embrasures | A descending gate of light |
| Orrery | A hollow square cage around a suspended two-eyed lens block | A bead travelling on a brass orbital rail |
| Sorrel | A cube of four tightly furled leaves | A branching vein under the front leaf |
| Cairn | Three square basalt slabs with offset edges | An opal seam in the broken lower slab |

## 01 · Kiln

**Character.** The steady one. Kiln seems to have been on the workbench before you arrived. When something catches its attention, the heavier eyelid opens first. The resulting moment of equal-eyed concentration is surprisingly warm.

**Form and finish.** Make a squat-looking 0.94-wide porcelain shell, 0.90 high and 0.91 deep. Round the top edges generously (0.085 radius), then cut the bottom edge almost square. Seat the shell on a narrow terracotta foot visible along the front and right. The upper face overhangs the eye recess by 0.045. Oat glaze (#DFD3B9) pools darker beneath the lip. A shallow thumbnail-sized chip at the lower left reveals umber clay (#784931). Restrict fine crazing to the glaze near this chip. The back has one wide, shallow thumb depression that catches a soft reflection when turned.

**Eyes.** Two horizontal cavities, the left 0.22 wide and the right 0.18. Each contains a warm-grey convex ceramic bead with a dark pupil fired into its surface. Give the right eye a lower resting lid. At neutral, both pupils sit just below the top lip. Curiosity raises the right lid and turns both beads up towards a point. For acknowledgement, hold the gaze and close both lids for one slow beat. The little clay foot stays planted.

**Status light.** Cut a triangular spyhole into the lower-right corner of the face. Diameter across the opening is 0.15. Three sloping clay reveal surfaces lead to a frosted triangular plug 0.035 behind the face. Unpowered, it reads as dark amber glass. At the crest of a pulse, the plug shows apricot (#FFAE68), the inner bevel picks up a softer version and the outer porcelain edge stays pale. A person viewing the bot head-on must see the triangle through the full pulse. The depth of this little opening is Kiln's signature.

**Three.js direction.** Model the cavities and spyhole as recesses in the mesh so their shadows survive a change of camera angle. Use a moderately rough ceramic base with a restrained clearcoat in close-up. Rotate the eye beads and translate separate curved lids behind the hood. Give an attention gesture 160 ms of eye motion, a 220 ms hold, then a 320 ms release. Bake cavity occlusion into the inner clay. Give the plug and its bevel two emission weights driven by the same scalar. At 32 px, remove the crazing, retain the chip as a flat patch, and open the right eye enough to keep a sliver of pupil.

## 02 · Spool

**Character.** An attentive collector of details. Spool appears to rewind a thought before answering. One reel makes a tiny correction after the other has stopped, as though it has found the exact word.

**Form and finish.** A squared cartridge in tobacco-brown phenolic (#503C31) has a boldly clipped upper-left corner. Inside a single broad front recess sit two mismatched reels. The left is large (0.33 diameter) and pale aluminium. The right is smaller (0.26) and blackened nickel with an ivory face ring. Set their hubs on the same horizontal line just above mid-face. A narrow inspection slot below them exposes a horizontal run of tape between two guides. Carry three broad grip ribs down the right wall. Leave most of the back uninterrupted.

**Eyes.** The reels supply the eye rims. Inside each hub, a dark oval on a floating cream insert supplies the pupil. Rotating flanges pass *behind* these inserts. Keep the pupils upright and give both inserts a short common gaze travel. To blink, slide a flat smoked shutter down across each hub. Spool can listen intently with one reel still winding and both pupils fixed on the user. That separation makes the object read as conscious.

**Status light.** Give the exposed tape a narrow translucent leader along its upper edge. Between the guides it makes a taut, luminous underline 0.50 long with a shallow dip near the take-up reel. At rest it is brown magnetic stock. A pulse lifts the whole edge to sea-glass green (#87EDBE), brightest at the take-up contact. Optional phase motion pulls a short grain of higher intensity along the lit edge. The grain is visible only while the underlying status input is lit.

**Three.js direction.** Use shallow cylinders for reels, bevelled hub recesses and one opaque tape ribbon with lengthwise UVs. Put the winding detail into the reel face texture. A response advances the two flanges by different angles over 300 ms, releases one by 3° over 120 ms, then stops. Keep reel rotation, gaze and shutter travel on separate pivots. Sample a one-dimensional brightness mask along the tape. For roster portraits, merge the small flange holes into broad dark sectors and render the tape edge at least two pixels thick.

## 03 · Pleat

**Character.** Quick, exact and slightly inquisitive. Pleat notices things at an angle. Its signature expression is a sideways glance followed by a minute adjustment of one fold, like someone squaring a sheet against the edge of a desk.

**Form and finish.** Build the cube from one apparent sheet of stiff, chalk-white drafting stock (#ECE9DB), with an ultramarine reverse (#343F79). The front consists of three broad planes. A diagonal ridge runs from lower left toward upper right. The top-right corner folds back on itself, truncating the outline there by 0.13 and exposing a dark triangular pocket. Continue two believable folds over the side and top so a three-quarter view explains how the object holds together. Keep paper thickness legible at the large cut edge, around 0.008. Use a few visible fibres only at that edge.

**Eyes.** Two narrow, scalene openings are cut across adjacent planes. Their upper edges incline in the same direction by about 8°. Place a round, ink-black disc on ivory backing behind each cutout. The apertures clip the discs into asymmetric wedges at rest. On attention, a fold hinge opens the nearer eye by 5° and both ink discs slide toward the point of interest. A blink is a brief meeting of the upper and lower paper edges. The diagonal construction should still feel composed when both eyes close.

**Status light.** The folded-back corner reveals one wedge of luminous vellum. Its broad end faces forward, and its fine end climbs the slanted crease onto the top. Unlit, the insert looks like blue-grey tracing paper. A pulse produces a lemon-yellow line (#F2D966) that widens into a triangular patch under the fold. Preserve a dark border between the insert and the eye nearest it. The paper hood should conceal the actual source from every approved camera angle.

**Three.js direction.** Author planar facets with intentionally split normals at the creases. Give the sheet true edge thickness only where the camera can resolve it. Animate separate fold panels about pivots on their crease lines. For a glance, pupils lead by 90 ms, the upper flap follows over 180 ms, then settles in one motion. Use a gradient across the vellum to suggest scattering toward the exposed edge. At compact size, keep three face tones, one dark crease and a wider wedge. Avoid thin black strokes around every polygon.

## 04 · Brine

**Character.** A patient little deep-sea observer. When the user moves, Brine's eyes arrive first. A bubble carries on moving for a fraction of a second after everything else has settled. That delayed movement gives the body a convincing weight.

**Form and finish.** Wrap a marine-blue pressure housing (#314C59) in a broad, square rubber collar (#233237). Four softened corner blocks set its cubic outline. Sink the top panel between them. Fit the front with two circular ports at unequal heights, one 0.25 in diameter and the other 0.21, in dull brass rings. A capsule-shaped sight glass spans 0.47 of the upper-front bevel. Its long axis is tipped up 5° on the right. Keep its contents visible from the front. Use one recessed service latch on the side and a shallow cross groove on the back.

**Eyes.** A pair of cream lenses sits deep inside the pressure ports. Blue-black pupils move over their surfaces with slight parallax. The left lens has more exposed white beneath the pupil, giving Brine a thoughtful, upward-looking expression. For a blink, two curved protective shutters meet vertically from the sides. A long look uses a slow 3° body roll with pupils compensating in the opposite direction.

**Status light.** The sight glass contains a single pear-shaped bubble in dark fluid. The bubble itself is the lamp. When off, a cream meniscus outlines its top edge. When lit, the entire bubble takes on cool mint (#A7F2D6) with a narrow bright crescent underneath. The rest of the tube stays dark. As Brine rolls, the bubble drifts toward the higher end, slows near the stop and recoils once through a very short distance. Brightness follows the platform pulse immediately even when the bubble is still travelling.

**Three.js direction.** Use an opaque capsule backplate, a masked interior plane and one fixed highlight on the rim. Slide a shaded bubble sprite along a bounded one-dimensional track. Drive its position with a damped spring targeting the high end from body roll. Limit its travel to ±0.10, settle in roughly 500 ms, and clamp inside the glass. This construction needs no fluid simulation or stacked transparent shells. At 32 px, enlarge the bubble to a three-pixel lozenge. Keep the unlit pressure-port highlights weaker than the lit bubble.

## 05 · Selvedge

**Character.** Quietly sociable. Selvedge listens by drawing one corner of its face a little closer. Releasing that tension gives it the suggestion of a smile, even though the face has no mouth.

**Form and finish.** Stretch a heavy aubergine textile (#503E50) over a firm cube. The corners are pinched and tucked, the edges are nearly straight, and the front has a shallow central depression. A single pale woven band travels over the left shoulder, down the side and under the base. At the front-right edge, leave a visible seam where the cover is pulled closed. The warp runs vertically across the face and bends gently around the pinches. Use an enlarged herringbone only on the side band. The difference in weave direction should explain how the cover was cut.

**Eyes.** Embroider two thick, ivory crescents into shallow almond-shaped cloth depressions. Fill the inner opening of each crescent with a black satin stitch whose direction sets the gaze. In neutral, the left crescent is open and the right is nearly a line. Attention stretches both depressions upward, revealing the embroidered pupils. A blink draws the top and bottom lips of the cloth together. Preserve a slight outward bow at each outer corner. This character should still appear to look at someone with no glossy eye highlights at all.

**Status light.** The final return stitch on the front-right seam is a thick loop of optical cord. Two dark needle holes anchor it 0.13 apart vertically. The cord bows 0.035 from the front, safely inside the bounding cube. Off, it looks like pearly grey thread. On, light enters both ends and meets at the crown in a muted rose (#FF9EAE). Retain a darker groove down the cord even at peak intensity so the twist is visible. This loop is the only return stitch large enough to read at avatar scale.

**Three.js direction.** Use a normal map for fine weave, broad vertex deformation for tension and hand-authored morph targets for lids and the listening tuck. Keep eye stitches on the deforming surface with matched vertices or shared morph deltas. Raise the cheek by at most 0.018 over 280 ms. Return over 450 ms. Make the luminous stitch a low-sided swept tube with lengthwise UVs and an emission mask brightest near the anchors at low input. Mipmap the textile and fade fine normals with distance to prevent shimmer. For a tiny portrait use a solid plum face, two pale crescents and one broad rose loop.

## 06 · Tally

**Character.** Dry wit in the form of a station clock. Tally can acknowledge a complicated request with one crisp mechanical blink. Its comic beat comes from the second eye apparently taking a fraction longer to reach the same conclusion.

**Form and finish.** Form a squared, bottle-green enamel case (#28473E) with a rolled front lip and a slightly recessed cream fascia. Two almost-square display windows, each 0.25 wide, sit side by side high on the face. Their broad black surrounds give Tally its unmistakable spectacle shape. A plinth beneath the displays occupies the lower third. At its left edge is a three-step indexing slot. Its middle tab extends only 0.035 beyond the plinth face and remains behind the outer lip. The sides have one long folded-metal seam.

**Eyes.** Each eye is a pair of warm ivory split flaps. Paint one large black, slightly off-centre dot across the two halves. Author a small set of complete eye tiles for centre, left, right, half-lidded and closed. Switching gaze turns the upper flap down around the horizontal seam to reveal the next tile. Let the right eye start 55 ms after the left. During a blink, the briefly visible closed tile carries one thin dark lashless line. Keep the face blank and patient between changes.

**Status light.** Edge-light the stepped end of the index tab. Its visible outline resembles three little descending stairs, with one face aimed directly forward. Off, the tab looks like aged ivory acrylic with a polished edge. A pulse illuminates that edge in mandarin (#FFAC64) and catches the underside of the index slot. The stair silhouette stays visible at steady power. This feature sits below and left of both pupils so the two moving flap windows can never be mistaken for its signal.

**Three.js direction.** Use an atlas of eye tiles, stationary backing halves and a two-sided rotating flap per eye. Change the visible atlas region as the moving flap passes edge-on. Complete a flip in about 145 ms, with a brisk arrival and a 2° mechanical rebound. If input changes mid-flip, finish the current flip and go directly to the newest requested tile. Use an opaque bevelled tab with a narrow emissive strip. At small size, thicken the tab into an unmistakable stair and switch directly between intact eye tiles.

## 07 · Rook

**Character.** A small, unflappable keeper of the door. Rook's neutral gaze is level and serious. Its welcome is a tiny upward peek from under the central battlement, delivered with the formality of someone lifting a hat.

**Form and finish.** Cut three blunt battlements into the front edge of a cube of blackened iron (#41464A). Continue the corner blocks down the sides, leaving an inset central wall. Deep notches, each 0.12 wide and 0.11 high, give Rook a recognisable skyline. Chamfer the exposed corners until the bare metal catches a thin silver reflection. Below the battlements, carve two rectangular viewing slots. In the lower centre, recess a low gatehouse opening with a straight lintel. A rear face of broad plates and two recessed hinge straps completes the construction.

**Eyes.** A small bone-white rectangular tile sits behind each viewing slot. A square black notch in the tile acts as a pupil. Slide the tiles sideways to look and vertically to narrow the eyes under the lintels. The left tile can rise just 0.012 higher than the right. Acknowledgement raises both tiles and tips the upper wall forward 2°. For a protective, concentrated look, shift both tiles down together until only their pale lower edges remain.

**Status light.** Fit the gatehouse with one translucent comb. Its header is visible under the lintel even when the teeth are retracted. Off, it reads as milky smoked glass. On, the header and three blunt teeth glow periwinkle (#A7ADFF). During a spatial sweep the lit teeth may descend by 0.055 into the dark gate opening, as though a portcullis of light were sliding into place. The header supplies immediate, continuous visibility through the whole movement. At steady power, show the complete comb in its fixed display position.

**Three.js direction.** Make the upper wall a pivoting insert within fixed corner posts. Use genuine slot depth and a small matte lining behind each tile. Animate the comb with one vertical transform inside a capped sleeve. Give its travel a 200 ms ease-out with a hard, precise stop. The unlit wall receives a baked shadow under the lintel, and a separately masked inner bevel takes a fraction of the comb emission. At compact scale exaggerate the roof notches and render the gate as one luminous squared arch with two tooth gaps.

## 08 · Orrery

**Character.** An observer that can hold the user's gaze while the world seems to turn around it. Its most characteristic action is a small internal rotation followed by the eyes returning to level, much like a bird stabilising its head.

**Form and finish.** Build an open cube from square-section, satin-brass struts (#A48452), 0.05 thick, with dark ceramic right-angle joints. The front corners have distinctive mitred flats. Suspend a midnight-blue lens block (#263745), 0.49 wide, near the centre on two visible trunnions. Around it sits a single brass orbit, radius 0.35, tilted to project as a broad ellipse. The open space between rail, block and frame is part of the silhouette. Keep the lower front strut below the eyes. Use a rear diagonal brace offset from the eye line.

**Eyes.** Set two pale circular convex lenses into the central block. Each contains a dark vertical slit and a narrow inner rim. The block turns to face the source of attention. Its lenses counter-roll independently to recover the vertical slits. For a blink, curved shutters sweep across from the upper outer corners. The gaze should feel intent even when the cage is viewed from one side.

**Status light.** Thread one opal bead onto the orbit. The neutral parking point is above and right of the eyes, inside the front opening. Unlit, the bead is recognisable by a black equatorial score. A pulse makes it luminous glacier blue (#96DBFF) while preserving the score. If phase travel is requested, it moves over a short, camera-visible upper arc. The rail remains brass. Constrain the arc for both approved portrait angles so the bead never passes behind a strut or either eye.

**Three.js direction.** Use nested yaw and roll groups for the trunnions, one fixed ring mesh and a bead positioned parametrically on that ring. Gaze changes rotate the block up to 7°. The lenses recover over 240 ms with a 70 ms delay. Clamp bead travel to a vetted arc of roughly 32°. Use the shared environment reflection to pick out the brass. Merge static cage sections and reserve actual geometry for open spaces that affect the contour. In the compact portrait thicken the struts, omit the rear brace and enlarge the bead until its clearance is obvious.

## 09 · Sorrel

**Character.** Alert in the way a plant on a windowsill seems alert to morning light. Sorrel turns its face toward the user by slowly drawing one leaf taut. A small eye glance midway through that long movement gives it a sense of intention.

**Form and finish.** Four broad leaves fold tightly around a cubic core, like a hand-wrapped parcel. The front leaf overlaps from bottom-left to upper-right. Its flattened tip folds onto the top, leaving a small V-shaped cleft in the upper contour. The side leaves have rolled hems that account for the thickness of the cube. Use dark olive (#425442), dusty sage (#849877) and a dry burgundy reverse (#65464D). Give the main leaf a waxy ridge and a comparatively matte blade. Secondary veins fall away before they reach the edge.

**Eyes.** Two pale seed-shaped eyes nestle under opposing leaf edges in the upper half of the face. Their tapered ends point outward. Each has a small, deep brown pupil seated toward its round end. The overlying leaves make naturally inclined brows. Let the pupil look first, then gently lift the front edge so the other eye opens a little further. Closing the eyes draws both leaf edges down until the seeds disappear. Keep the face visible in full leaf shadow.

**Status light.** Inlay one translucent midrib with two unequal side branches in the lower-front leaf. The result is a distinctive asymmetric Y extending roughly 0.30 across the face. Off, it reads as a raised pale vein. Under a pulse, the base takes warm chartreuse (#D1E987) and the branches carry a narrower echo toward their tips. A steady input illuminates the complete vein. Leave a gap between the vein and each eye large enough to survive a 32 px crop.

**Three.js direction.** Model four broad opaque shells with rolled rims. Use a dedicated morph for each visible eyelid edge. A separate bend target pulls the front leaf tip up to 0.025 toward the crown over 600 ms. Follow the primary bend with a slight relaxation of the rear leaf. Put the midrib on the deforming leaf itself, using one emission mask and a second texture channel for distance from its base. Use that channel to stage the optional spatial sweep. Let the waxy highlight travel naturally with the changed surface normal. At compact size, keep the leaf overlap, V-cleft and three thick vein strokes.

## 10 · Cairn

**Character.** Deliberate, with a quiet sense of humour. Cairn looks immovable until its eyes have already shifted sideways and the top slab follows them one measured beat later. The base never budges.

**Form and finish.** Stack three square slabs of basalt. The lower slab is 0.31 high, the eye-bearing middle slab 0.30, and the cap 0.27. Leave a narrow dark separation at each joint. Give the lower and upper slabs opposing lateral offsets of 0.025. The stone is graphite (#454749), with one large cleaved plane on the right and a few angular mineral inclusions visible only near that plane. The cap is flat enough to rest a cup on. Its overhang serves as a brow. Cut a short, stepped diagonal fracture across the lower slab and around its right corner.

**Eyes.** Inset two pale river-stone ovals in the middle layer. The left stands nearly upright and the right lies at a slight angle. Each has a dark mineral inclusion that reads as a pupil. Rotate the ovals within their sockets to glance, keeping their outlines clear of the cap. To blink, the eyes sink behind small fixed lower lips while the cap settles 0.018. The two dark slab joints must stay thinner than the exposed eyes, even in the most half-lidded pose.

**Status light.** Fill the lower slab's fracture with milky opal. The vein runs diagonally up the front, takes one deliberate step, then turns the corner onto the right wall. Off, it is a thin, pale mineral intrusion. Lit, its centre takes on copper-pink (#FFAD91). Slightly brighter pockets at two changes in thickness make the stone seem to hold light deep inside. The fracture belongs entirely to the lower slab. The moving horizontal joints above it remain dark.

**Three.js direction.** Give the cap and eye slab separate translation pivots, with a fixed base and an explicit maximum lateral travel of 0.018. For the signature glance, move the pupils in 130 ms, wait 160 ms, then shift the cap over 340 ms. Keep the response critically damped. Bake fine pits into roughness and normal textures. Give the opal a narrow inset mesh with a continuous UV path around the corner. At small scale remove speckles and retain one clear step in the bright vein. Widen one inter-slab shadow just enough to distinguish the stack from Kiln's smooth shell.

## One shared Three.js environment

### Asset boundary and client integration

Deliver one self-contained GLB per character at build time, a compact portrait derived from the same approved design, and a small catalogue mapping stable character IDs to local asset paths. Use the lowercase character name as the ID. Store the chosen character ID separately from the agent instance ID and display name. A user can rename an agent, assign a different character or run two copies of Kiln. Each copy needs independent eyes, motion and light.

Use the same scene module in the web client and, where live 3D is wanted, in a locally packaged WebView hosted by the Compose app. Compose owns navigation, labels and interaction. Pass the latest presentation values into the scene when the Android view attaches or resumes. Bundle the character assets, textures and environment locally for self-hosted and offline use. A native list or notification can use the compact portrait plus its separately exported lamp mask. The same intensity input should light the same feature in both views.

| Asset or runtime element | Responsibility |
|---|---|
| Character root | One stable pivot at floor centre. Scene placement and portrait framing belong to the host. |
| Body and face groups | Neutral construction, component pivots, eyes, lids and optional morph targets. Pivot each moving part about its physical hinge or centre. |
| Lamp group or material slot | An independently addressable optical surface per instance. Include a mask or named secondary surface for local reflected colour when the sheet calls for it. |
| Gesture clips or procedural poses | A rest pose, a blink, an acquire-gaze action and one signature acknowledgement. The same logical action can shift a slab, flip a tile or tighten a fold. |
| Shared scene resources | One renderer, render loop, studio environment, tone mapping setup and camera convention per active surface. Share static geometries, textures and immutable materials between copies. |
| Compact portrait | Front-biased crop, unlit base and matching greyscale emission mask. Export in exact registration, including padding. The app can tint and composite the mask at runtime. |

### Studio and camera

Use a soft industrial-design studio as the common setting. Start with an orthographic camera looking toward the face centre at y = 0.49, from the front-right at 14° yaw and 8° elevation. Use a square crop in which the projected object occupies about 80% of the width. The standard three-quarter inspection view uses 25° yaw and 12° elevation. The compact crop may move toward head-on to save an eye from disappearing behind its rim. Derive any thumbnail crop once per character so a live list never jumps between framings.

Light the collection from upper front-left with a large softbox reflected in a shared prefiltered studio environment. A broad, low-strength front-right fill should reveal black rubber, ink and iron. Add a narrow rear-right reflection to pick out folded edges and open brass tubing. Start with the fill about one-third as strong as the key and tune the common scene against both white Pleat and dark Rook. Ground each object with a soft contact patch sized to its actual base. Give Orrery four small contacts under the frame corners. Keep the optional background matte neutral grey. For transparent UI surfaces, retain the contact patch as a separable layer.

Use MeshStandardMaterial for the general metallic/roughness workflow. Treat ceramic glaze, waxed leaf and coated enamel as candidates for MeshPhysicalMaterial in the large view. Restrict extra shading features to the surfaces where the difference is visible. Supply the brushed reels and brass frame with a reflection large enough to describe their curvature. Author colour textures in sRGB, keep roughness, normals and scalar masks as data, and composite emission in linear space before output conversion. Lock exposure and tone mapping across the lineup. Calibrate each lamp's gain under that same exposure. The minimum presentation must work with bloom disabled. [Three.js standard material](https://threejs.org/docs/pages/MeshStandardMaterial.html) · [Three.js physical material](https://threejs.org/docs/pages/MeshPhysicalMaterial.html) · [Three.js colour management](https://threejs.org/manual/pages/color-management.html)

### Eyes, animation and timing

Use one frame clock for the scene. Give each character independent action state and a stable timing seed derived from the agent instance ID. An authored clip can use an AnimationMixer rooted at that instance. Procedural lids, eyes and springs receive elapsed seconds from the same scheduler. Give each transform or morph channel one final writer. For example, a gaze clip may rotate Brine's housing while its eye controller owns the compensating pupil angle. Two concurrent systems writing the same pivot will erase an expression or make it judder. [Three.js AnimationMixer](https://threejs.org/docs/pages/AnimationMixer.html)

- **Rest.** Start in the authored pose. For ordinary blinks, begin with an irregular 4–9 s interval per instance and adjust by character. Tally uses its mechanical flip time. Kiln can linger with one lid lower. Keep most bodies completely still between gestures. In a group of ten, the user should be able to read a sentence beside them without ten simultaneous bids for attention.
- **Directed gaze.** Accept a normalised horizontal and vertical target. Clamp displacement to the visible aperture as part of each character's rig. Hold a supplied target until it changes. A selected bot can look toward a newly opened panel or back at the user. Pointer motion over another agent's card belongs to that agent alone.
- **Acknowledgement.** Play the signature response once per distinct trigger. Coalesce repeats while a gesture is in flight. Retarget gaze immediately where the mechanism allows it. Tally's pending eye tile holds the newest target while the flap finishes its cycle. End each action in a pose from which the next action can begin cleanly.
- **Reduced motion.** Hold a clear attentive pose, remove idle motion and orbital, bubble or flap travel, and show the light at the platform's steady representative intensity. Retain the host's text or icon for the actual state. The user can still identify the character, see where its light lives and read its status.
- **Resume.** Stop ticking invisible views. When a view returns, read the latest gaze and lamp values, restore a settled pose, and resume from current time. Discard stale transient gestures. Clamp animation deltas after resume so a dormant spring cannot fling part of a model outside the cube.

### The status-light contract

The host owns the meaning of a signal. The character receives the current optical input. Reserve fields independently so pulse timing can be assigned later without revising a GLB or painting a new avatar.

| Input | Range or convention | Character obligation |
|---|---|---|
| Intensity | 0–1, sampled from a host-owned envelope | Zero gives the material's unlit appearance, one gives its calibrated peak. The complete light can sustain a steady intermediate value indefinitely. |
| Tint | Optional sRGB colour | Use the character's art-directed tint when omitted. Honour a supplied tint on the emitter and its local reflected component. Preserve shape through value and contour. |
| Travel phase | Optional normalised 0–1 along the authored path | Used only for designs with spatial motion or a travelling highlight. With no phase, use the stable display pose. A sweep never delays the underlying intensity response. |
| Steady equivalent | 0–1, supplied by the host for the current state | Use for reduced-motion and static presentations. This gives a useful steady reading even if a live pulse happens to be at its trough. |
| Signal revision and start time | Host-owned identity and time origin for an active envelope | Repainting or remounting an avatar must not restart the pulse. Use the same active phase in a roster and its detail view. |

Create independent mutable lamp parameters for each live instance. A shared read-only mask is fine. An intensity change on one copy of a character must never change another copy. Where emission appears to spill, use a softly masked second material region driven from the same scalar. No per-character point lights are required in the roster. Where the lamp moves, attach any local halo to the emitting piece or constrain it to the same track. A glow painted onto the wrong part will betray the illusion as soon as Brine tilts.

For art review, drive all ten with the same slow ramp from zero to full over 600 ms, hold for 400 ms and return to zero over 600 ms. Repeat once with neutral white and once in greyscale. Inspect each character at the midpoint as well as the peak. A well-tuned lamp still has visible material texture at peak and a readable silhouette at half power. These timings belong to the review fixture.

### Rendering ten at once

Use a single scene for a spatial lineup. For avatars distributed through a scrolling dashboard, one shared canvas can render visible portraits into viewport/scissor rectangles. Preserve each tile's aspect ratio and clear its colour/depth region deliberately. Cache settled 2D portraits when all that changes is the status mask. Stop work for hidden tiles. For a full-screen selected agent, increase detail on that instance while the roster can continue to use its compact presentation. [Three.js WebGLRenderer](https://threejs.org/docs/pages/WebGLRenderer.html)

Start the roster LOD at roughly 2,000–5,000 visible triangles and 4–8 draw calls per bot, excluding shared scene work. Use one texture atlas where practical, merge static shell parts, and preserve independently moving parts only where motion identifies the character. The selected close-up can start around 12,000–20,000 triangles. These are proposed build budgets. Validate 30 fps with ten visible companions on the chosen entry-level Android device and a Pi 400 browser, with device-pixel ratio initially capped at 1.5. Record actual frame times on each target. If a live roster misses budget, keep the selected companion live, use registered portrait masks for the others, and preserve the same state timing. If renderer creation fails, the compact portrait provides the complete presence view.

### Acceptance at design handoff

1. **Recognition.** Show the ten unlabelled, unlit characters in greyscale. After seeing the named roster once, a reviewer should be able to match each back to its name and describe one construction feature. Rework any pair distinguished only by colour.
2. **Expression.** Review a still of neutral and alert poses and a short motion study of the signature acknowledgement for each character. Cover the lamp. The eyes must still establish direction of attention. Cover the eyes. Motion should still feel physically appropriate to paper, iron, wet glass or cloth.
3. **Envelope.** Inspect each asset from front, side and top at rest and at its largest gesture. Check animated vertices, including morphs and moving lamp parts, against the unit cube. Nothing intersects an eye, clips the housing, slips through a socket or changes the tile layout.
4. **Status readability.** Compare off, half and full intensity at 256, 64 and 32 px on light and dark UI backgrounds. Evaluate the approved compact portrait at 32 px. Both eyes, the emitter location and one defining contour must survive. Signal colour and bloom can be disabled for this test.
5. **Shared behavior.** Put two copies of one character between eight others. Direct one copy to blink and light the other's emitter. Test repeated triggers, an offscreen return, a switch to reduced motion and a web-to-Android view of the same active signal. Each instance should keep its own gaze, signal and timing.
6. **Stillness.** Leave the ten-character lineup open for a minute. The rhythm should feel like ten individuals sharing a room. If the eye keeps getting dragged away from the selected agent, shorten the neighbouring gestures or increase the time they spend at rest.
