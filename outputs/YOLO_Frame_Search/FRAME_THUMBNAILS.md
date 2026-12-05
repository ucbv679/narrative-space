# Frame thumbnails in the 3D story sculpture

Use **Character images** and **Scene backgrounds** beside the line-field options to enable each layer independently. The preference is remembered in this browser. It only changes the web visualization and never changes the Blender scene, original frames, annotations or identities.

Actual images are positioned on character curves or within their recorded locations. The timeline controls the current representative image. Hover for a larger preview and original-film time range; click to open the existing frame editor. A browser below the canvas lets you jump to any representative group and choose any retained original frame in that group.

The Images selector offers 64, 256 (default), 512, or All character/unverified-image representatives from the revealed timeline. Scene backgrounds have their own quantity selector. Images form a chronological ribbon along their actual curve positions, following the user hand sketch. Cards have gentle tangent-based rotation and small deterministic offsets; overlap is allowed and there is no grid snapping. All includes every eligible group; dense views use smaller images, with a larger hover preview. The current representative stays highlighted. All groups remain accessible using the timeline and group navigation. There are no point markers for film frames. PNG export includes the currently visible images.

Visual grouping is deliberately conservative: only consecutive original-film frames within 3.1 seconds may merge, their character/location metadata and story segment must match, and both 256-bit difference hash plus RGB pixel comparisons must be close to the group's anchor and previous frame. Returning shots at a different time, changed annotations, missing/stale signatures, and chronology boundaries stay separate. Unclassified locations retain the previous hidden-in-chart policy.

`frame_nodes.py` stores derived visual signatures in `frame_visual_signatures`. Run `python frame_nodes.py` with the app Python environment to refresh signatures after importing new film frames. New or changed files without valid signatures remain individually accessible and do not merge. Signature generation never modifies source images. Grouping is recomputed from current annotations on each line-data request.

The first full-movie pass cached 5,033 sampled frames. Of 4,848 classified frames, 470 were combined into neighbouring representatives, leaving 4,378 groups. The 185 unclassified title/transition frames stay hidden from this diagram. Counts can change with future annotations and filters.

Dense modes use cached 96px image tiles and a six-request loading queue. Changing density or turning thumbnails off cancels queued work that is no longer needed. Display count and loaded-image count are shown separately.

Curve-card layout: card centres stay close enough for the corresponding curve to pass through the image. Sizes follow zoom; chronological positions and source frame groups remain unchanged. Rotated-card hit testing preserves click-to-edit and hover previews.

Scene backdrops: visually verified person-free frames are larger, slightly muted cards outside the four base edges, drawn before the ground/buildings/character curves. Character images retain their curve-card placement. Active person boxes, recorded characters and existing face detections block scene-only classification, including unnamed people and when identity proposals are hidden. Remaining candidates were visually reviewed; bodies, body parts, text-only cards and uncertain views were not approved. Source fingerprints invalidate approvals when images change. Verified scene context remains available under character filters, while time/place/dataset filters still apply.

The initial review approved 138 representative scene groups (159 sampled frames). Evidence and contact sheets are in data/scene_backgrounds. Classification is derived display metadata and does not alter identities, boxes or location annotations. Newly imported or unverified scenes are not silently declared person-free.

Independent background controls: **Character images** controls curve cards; **Scene backgrounds** separately controls scenic panels. **Backgrounds** offers 4 / 8 (default) / 16 / 32 / All. Either layer can be displayed on its own; preferences are remembered.

Scene panels are arranged in evenly spaced groups outside the four projected base edges. Their bottom edges are parallel to the neighbouring base edge, with a uniform image size and collision-tested gaps. They are independent display panels, not a chronological ribbon; no connecting line is drawn. Geometry is recalculated as the view rotates. High panel counts reduce panel size to maintain spacing. The model leaves a small camera margin for the panels.
