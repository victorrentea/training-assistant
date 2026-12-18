"""Make Quartz's graph look like Obsidian's graph view.

Quartz exposes forces and font size as options, but not node size, label
placement or colours, so this edits its renderer before the build. Every
replacement must match exactly once: if Quartz changes the code upstream,
the build fails here instead of silently shipping the old look.
"""
import pathlib
import sys

path = pathlib.Path(sys.argv[1])

PATCHES = [
    # A lit edge is drawn as dashes (below): told apart, when frozen, from one at rest.
    ("""type LinkRenderData = GraphicsInfo & {
  simulationData: LinkData
}""",
     """type LinkRenderData = GraphicsInfo & {
  simulationData: LinkData
  dashed?: boolean
}"""),
    # Obsidian keeps hubs only a bit larger than leaves; sqrt made index/log/overview giant.
    ("return 2 + Math.sqrt(numLinks)",
     "return 3 + Math.log2(1 + numLinks)"),
    # One neutral node colour like Obsidian; the current page keeps the accent.
    # Seen/unseen instead of Quartz's teal "visited": a note never opened
    # on this browser is the high-contrast grey, one already read the dim one
    # (note-pane.ts keeps the list), so what is left to read stands out.
    # A shining note (a takeaway, or starred by participants) is a yellow star: its
    # label turns the burst's gold, outlined in black so it stays readable over the
    # burst (Victor, 2026-10-21). Once read, its dot is grey like any read note, and its
    # label and burst fade to grey too (labelLook, graph-takeaway.ts fade; Victor,
    # 2026-12-04: a read star was still gold, and drew the eye from what is left to read).
    # The open note's dot keeps the colour it had when opened, until its popover
    # closes: opening marks it read, but it turns grey only then (dotSeen; Victor,
    # 2026-10-29).
    ("""    } else if (visited.has(d.id) || d.id.startsWith("tags/")) {
      return computedStyleMap["--tertiary"]
    } else {
      return computedStyleMap["--gray"]
    }""",
     """    } else if (!dotSeen(d.id)) {
      return computedStyleMap["--wiki-unseen"]
    } else {
      return computedStyleMap["--wiki-seen"]
    }"""),
    ("""        fill: computedStyleMap["--dark"],
        fontFamily: computedStyleMap["--bodyFont"],""",
     """        ...labelStyle(labelLook(nodeId), computedStyleMap),
        fontFamily: computedStyleMap["--bodyFont"],"""),
    # Labels visible from the start and hanging under the node, not floating above it.
    ("""      alpha: 0,
      anchor: { x: 0.5, y: 1.2 },""",
     """      alpha: 1,
      anchor: { x: 0.5, y: 0 },"""),
    ("""      color: color(n),
      alpha: 1,
      active: false,
    }

    nodeRenderData.push(nodeRenderDatum)""",
     """      color: color(n),
      alpha: 1,
      active: false,
      radius: nodeRadius(n),
      badge,
      pencil,
      takeaway,
      look: labelLook(nodeId), // as its label was styled
    }

    nodeRenderData.push(nodeRenderDatum)"""),
    ("n.label.position.set(x + width / 2, y + height / 2)",
     "n.label.position.set(x + width / 2, y + height / 2 + n.radius + 2)"),
    # No Pixi garbage collector. It marks a renderable as used only when its render
    # group's gcTick equals its instruction set's, and Pixi (8.15 to 8.22 at least)
    # advances that only on the stage's own group: everything in a nested render group
    # (dots, labels, badges, glows) counts as unused and has its GPU data unloaded
    # every 60-90 s while still on screen. Its batch objects go back to a pool while the
    # group's cached instructions still draw them, so a long-open graph showed a
    # badge with another's geometry, cut short - a black blob with a grey corner where
    # the picture was - until a hover rebuilt it (Victor, 2026-11-02). The graph is
    # small and destroyed on every re-render, which frees everything anyway.
    ("""    preference: "webgpu",
""",
     """    preference: "webgpu",
    gcActive: false,
    renderableGCActive: false,
"""),
    # Badges on the dots (graph-badges.ts): a picture, 🔗 ⚓ 🎬, so the notes worth opening
    # stand out. In a container of their own: the zoom handler fades every label when
    # zoomed out, and the badges must stay. Over the edges and a shining note's glow,
    # under the dots and their titles: a title is never hidden under them, nor they
    # under a burst (Victor, 2026-10-23 - above the labels, then under the glow).
    ("""  stage.addChild(nodesContainer, labelsContainer, linkContainer)
""",
     """  stage.addChild(nodesContainer, labelsContainer, linkContainer)
  const badgesContainer = new Container<NoteBadge>({ zIndex: 1.8, isRenderGroup: true, eventMode: "passive" })
  stage.addChild(badgesContainer)
  const noteBadges = await loadBadges(fullSlug)
  // The ✏️ on a note edited since it was read here (graph-badges.ts EditPencil): over
  // the dots and the Follow ring.
  const pencilsContainer = new Container<EditPencil>({ zIndex: 2.6, isRenderGroup: true, eventMode: "none" })
  stage.addChild(pencilsContainer)
  const badgeColors: BadgeColors = {
    glyph: computedStyleMap["--wiki-glyph"], // the grey of the ⚓ emoji, so the drawn glyphs match it (Victor, 2026-10-23)
    count: computedStyleMap["--wiki-quiet"], // a detail: it mustn't jump out (Victor, 2026-10-23)
    outline: computedStyleMap["--wiki-outline"],
    outlineEmoji: document.documentElement.getAttribute("saved-theme") === "dark",
    font: computedStyleMap["--bodyFont"],
  }
  // The yellow ring around the note the trainer has open (Follow, note-pane.ts): above
  // the dots, under their labels; clicks go through it to the dot.
  const ring = new Graphics({ zIndex: 2.5, eventMode: "none" })
  stage.addChild(ring)
  const ringColor = computedStyleMap["--wiki-follow-ring"]
  let ringedNode: NodeRenderData | null = null
  // The trainer's next star (graph-takeaway.ts nextStarCue): the triangles like the
  // ring, under the labels, so they never hide a name; the arrow over everything.
  // A click on the arrow pans the graph, the zoom kept, until that dot is on screen
  // with as many of the other most-starred unread ones as fit (graph-takeaway.ts
  // framingPan), and opens nothing (Victor, 2026-11-11).
  const showStarCue = graph.classList.contains("global-graph-container") && onHostMachine()
  const starCue = new Graphics({ zIndex: 2.5, eventMode: "none", cursor: "pointer" })
  stage.addChild(starCue)
  const starCueColor = computedStyleMap["--wiki-star-cue"]
  let arrowTo: string | null = null // the note the arrow points at, while it shows
  let cueDots: Parameters<typeof framingPan>[0] = [] // the unread starred dots, on screen, last frame
  const panToStar = (id: string) => {
    const { dx, dy } = framingPan(cueDots, id, width, height)
    const from = currentTransform
    const start = performance.now()
    const step = (now: number) => {
      if (stopAnimation) return
      const t = Math.min((now - start) / 450, 1)
      const e = t * (2 - t)
      const view = zoomIdentity.translate(from.x + dx * e, from.y + dy * e).scale(from.k)
      select<HTMLCanvasElement, NodeData>(app.canvas).call(zoomBehavior.transform, view)
      if (t < 1) requestAnimationFrame(step)
      else saveView(view) // a view the trainer chose, as if he had dragged there
    }
    requestAnimationFrame(step)
  }
  starCue.on("pointertap", (e) => {
    e.stopPropagation()
    if (arrowTo) panToStar(arrowTo)
  })
  // Key takeaways and participants' stars (graph-takeaway.ts): a golden starburst over
  // the edges, under the dots, and a star left of each dot, above everything - the
  // trainer's takeaway on his machine, the participant's own star in the participant
  // page.
  // From level 3 a soft glow spreads under the bursts, under every dot's burst.
  const takeawayHazeContainer = new Container({ zIndex: 1.4, isRenderGroup: true, eventMode: "none" })
  const takeawayGlowContainer = new Container({ zIndex: 1.5, isRenderGroup: true, eventMode: "none" })
  // The reader's own stars (graph-takeaway.ts ownTexture): over every dot's burst.
  const ownGlowContainer = new Container({ zIndex: 1.6, isRenderGroup: true, eventMode: "none" })
  stage.addChild(ownGlowContainer)
  const starsContainer = new Container({ zIndex: 4.5, eventMode: "passive" })
  stage.addChild(takeawayHazeContainer, takeawayGlowContainer, starsContainer)
  const hovered = hoverGlow(computedStyleMap["--dark"])
  stage.addChild(hovered)
  // Comets carrying new stars onto their dots (graph-takeaway.ts drawComet): above the
  // dots and badges, under the stars by the labels.
  const cometGfx = new Graphics({ zIndex: 4.4, eventMode: "none" })
  stage.addChild(cometGfx)
  type Comet = { id: string; d: DotShine; sx: number; sy: number; start: number }
  const comets: Comet[] = []
  const flashes: { id: string; start: number }[] = []
  const shownTotal = new Map<string, number>() // stars per dot as last drawn
  let shownOnce = false // the first shine() after the stars arrived just draws: no comet for stars already there
  const takeawayColors: TakeawayColors = {
    on: computedStyleMap["--wiki-takeaway"],
    burst: computedStyleMap["--wiki-burst"],
    pastBurst: computedStyleMap["--wiki-burst-past"],
    off: computedStyleMap["--wiki-takeaway-off"],
    halo: computedStyleMap["--light"],
    mine: computedStyleMap["--wiki-mine"],
    font: computedStyleMap["--bodyFont"],
  }
  let starredIds: ReadonlySet<string> = new Set()
  // For a test (the canvas has no DOM): where the starred dots and the other ends of
  // their edges are on screen right now.
  ;(graph as HTMLElement & { takeawaysOnScreen?: () => unknown }).takeawaysOnScreen = () => {
    const rect = app.canvas.getBoundingClientRect()
    const { x, y, k } = currentTransform
    const at = (d: NodeData) => ({ x: rect.left + x + k * (d.x! + width / 2), y: rect.top + y + k * (d.y! + height / 2) })
    return nodeRenderData
      .filter((n) => starredIds.has(n.simulationData.id))
      .map(({ simulationData: d, radius }) => ({
        id: d.id,
        ...at(d),
        r: k * radius,
        edges: linkRenderData
          .map(({ simulationData: { source, target } }) => (source.id === d.id ? target : target.id === d.id ? source : null))
          .filter((o): o is NodeData => o !== null)
          .map((o) => ({ id: o.id, starred: starredIds.has(o.id), ...at(o) })),
      }))
  }
"""),
    # Drawn every frame: it moves with its dot, stays the same thickness on screen at
    # any zoom, like the edges, and breathes so a follower's eye finds it.
    ("""    tweens.forEach((t) => t.update(time))
""",
     """    ring.clear()
    const rn = ringedNode?.simulationData
    if (ringedNode && rn?.x !== undefined && rn.y !== undefined) {
      const k = currentTransform.k
      const pulse = (1 + Math.sin(time / 300)) / 2
      ring
        .circle(rn.x + width / 2, rn.y + height / 2, ringedNode.radius + (5 + 4 * pulse) / k)
        .stroke({ width: 3 / k, color: ringColor, alpha: 0.6 + 0.4 * pulse })
      moving = Math.max(moving, 8) // it breathes 4 px in and out
    }
    if (showStarCue) {
      const { x: tx, y: ty, k } = currentTransform
      const unread = nodeRenderData.flatMap((n) => {
        const { id, x, y } = n.simulationData
        const stars = starsWon(id as SimpleSlug)
        if (stars === 0 || isSeen(id) || x === undefined || y === undefined) return []
        return [{ id, stars, x: tx + k * (x + width / 2), y: ty + k * (y + height / 2) }]
      })
      cueDots = unread
      const cue = nextStarCue(unread, width, height)
      starCue.clear()
      starCue.zIndex = cue.kind === "arrow" ? 4.6 : 2.5
      arrowTo = cue.kind === "arrow" ? cue.id : null
      starCue.eventMode = arrowTo ? "static" : "none"
      if (cue.kind === "arrow") {
        const ax = (cue.x - tx) / k
        const ay = (cue.y - ty) / k
        drawChevrons(starCue, ax, ay, cue.angle, k, time, starCueColor)
        starCue.hitArea = new Circle(ax, ay, CHEVRON_HIT_RADIUS / k)
      } else {
        starCue.hitArea = null
        if (cue.kind === "aim") {
          for (const n of nodeRenderData) {
            const { id, x, y } = n.simulationData
            if (cue.ids.includes(id)) drawAim(starCue, x! + width / 2, y! + height / 2, n.radius, k, time, starCueColor)
          }
        }
      }
      // The canvas has no DOM: what the cue shows, readable from a test.
      graph.dataset.starCue = cue.kind === "arrow" ? `arrow:${cue.id}` : cue.kind === "aim" ? `aim:${cue.ids.join(",")}` : "none"
      // And where the arrow is, in the canvas's pixels, for a test to click it.
      graph.dataset.starCueAt = cue.kind === "arrow" ? `${Math.round(cue.x)},${Math.round(cue.y)}` : ""
      // The arrow drifts 6 px to and fro; the triangles turn around their dot, some 50 px out.
      if (cue.kind !== "none") moving = Math.max(moving, cue.kind === "arrow" ? 9 : 25)
    }
    tweens.forEach((t) => t.update(time))
"""),
    ("""    labelsContainer.addChild(label)
""",
     """    labelsContainer.addChild(label)
    const badge = makeBadge(noteBadges.get(nodeId), badgeColors)
    if (badge) badgesContainer.addChild(badge)
    const pencil = new EditPencil()
    pencilsContainer.addChild(pencil)
    const takeaway = new TakeawayMark(nodeRadius(n), takeawayColors, starMode(), (on) =>
      starMode() === "voter" ? toggleStar(nodeId, on) : toggleTakeaway(nodeId, on), starsReadOnly())
    takeaway.set(dotShine(nodeId))
    takeaway.setPast(pastDay.has(nodeId))
    takeawayHazeContainer.addChild(takeaway.glow)
    takeawayGlowContainer.addChild(takeaway.burst, takeaway.flare)
    ownGlowContainer.addChild(takeaway.own)
    starsContainer.addChild(takeaway.star)
    // An empty star fills under the pointer (graph-takeaway.ts): a frame for it.
    takeaway.star.on("pointerover", () => wake()).on("pointerout", () => wake())
    // The note's name is the star's label (Victor, 2026-12-16: a star is hard to hit):
    // under the pointer the name turns gold and the star fills, a click stars it. The
    // dot still opens the note. Not while the name has faded out with the zoom.
    if (takeaway.clickable) {
      label.eventMode = "static"
      label.cursor = "pointer"
      const shown = () => label.alpha > 0.2
      label
        .on("pointerover", () => {
          if (!shown()) return
          labelHovered = nodeId
          takeaway.hover(true)
          wake()
        })
        .on("pointerout", () => {
          if (labelHovered === nodeId) labelHovered = null
          takeaway.hover(false)
          wake()
        })
        .on("pointertap", (e) => {
          if (!shown()) return
          e.stopPropagation()
          takeaway.toggle()
        })
    }
"""),
    ("""        n.label.position.set(x + width / 2, y + height / 2 + n.radius + 2)
      }
""",
     """        n.label.position.set(x + width / 2, y + height / 2 + n.radius + 2)
      }
      if (n.simulationData.id === hoveredNodeId) {
        hovered.position.set(x + width / 2, y + height / 2)
        hovered.width = hovered.height = n.radius * 9
      }
      n.badge?.place(x + width / 2, y + height / 2, n.radius)
      const edited = isEdited(n.simulationData.id)
      n.pencil.show(edited, x + width / 2, y + height / 2, n.radius, time)
      if (edited) moving = Math.max(moving, 6 * currentTransform.k) // it breathes a quarter of its size
      // The star right after the note's name, on its line (graph-takeaway.ts).
      // The star after the name, like one more letter of it: a letter's gap after its
      // last one (the label's width takes in its outline, half of it each side), on its
      // baseline, half again as big as a capital (Victor, 2026-10-23; 1.5x 2026-12-16:
      // a capital's size was barely noticeable).
      const em = (n.label.style.fontSize as number) * n.label.scale.x
      const textEnd = n.label.width / 2 - (SHINING_LABEL_STROKE.width / 2) * n.label.scale.x
      const baseline = n.radius + 2 + baselineOf(n.label.style, SHINING_LABEL_STROKE.width) * n.label.scale.y
      n.takeaway?.place(x + width / 2, y + height / 2, textEnd + 0.06 * em, baseline, 1.02 * em)
      moving = Math.max(moving, (n.takeaway?.turn(time) ?? 0) * currentTransform.k)
      n.takeaway?.fade(dotSeen(n.simulationData.id))
      restyleLabel(n)
"""),
    # Keep a margin around each node for its label, so neighbouring labels don't collide.
    ("forceCollide<NodeData>((n) => nodeRadius(n))",
     "forceCollide<NodeData>((n) => nodeRadius(n) + 14)"),
    ("""    "--darkgray",
    "--bodyFont",
  ] as const""",
     """    "--darkgray",
    "--bodyFont",
    "--wiki-seen",
    "--wiki-unseen",
    "--wiki-follow-ring",
    "--wiki-takeaway",
    "--wiki-star-cue",
    "--wiki-takeaway-off",
    "--wiki-takeaway-text",
    "--wiki-burst",
    "--wiki-burst-past",
    "--wiki-mine",
    "--wiki-edge",
    "--wiki-glyph",
    "--wiki-outline",
    "--wiki-quiet",
  ] as const"""),
    # Hairline edges that stay the same thickness on screen at any zoom, like Obsidian:
    # the stage scales by the zoom factor k, so divide the width by k. A lit edge
    # (hovered dot, a link hovered in the note popover, or an edge of the dot whose
    # note is open) is thicker, to stand out.
    # A lit edge shows its direction by motion alone, no arrowheads (Victor, 2026-10-23 -
    # there was a head where it entered the linked dot): dashes creeping slowly along it,
    # from the linking note to the linked one, nothing under them; a two-way link, one
    # line of the same dashes, one way at a time (see below; it was a solid line). Which
    # edges light up: litEdge().
    ("""      l.gfx
        .lineTo(linkData.target.x! + width / 2, linkData.target.y! + height / 2)
        .stroke({ alpha: l.alpha, width: 1, color: l.color })
""",
     """      const lit = litEdge(l)
      const tx = linkData.target.x! + width / 2
      const ty = linkData.target.y! + height / 2
      if (lit) {
        moving = Math.max(moving, 12) // its dashes creep 12 px a second
        const k = currentTransform.k
        const sx = linkData.source.x! + width / 2
        const sy = linkData.source.y! + height / 2
        // Dashes from (x0, y0) toward (x1, y1), moving that way. On screen: 6px dashes,
        // 5px gaps, 12px a second.
        const dashes = (x0: number, y0: number, x1: number, y1: number) => {
          const len = Math.hypot(x1 - x0, y1 - y0)
          if (len === 0) return
          const dash = 6 / k
          const period = 11 / k
          const ux = (x1 - x0) / len
          const uy = (y1 - y0) / len
          for (let d = ((time / 1000) * 12) / k % period - period; d < len; d += period) {
            const a = Math.max(d, 0)
            const b = Math.min(d + dash, len)
            if (b > a) l.gfx.moveTo(x0 + ux * a, y0 + uy * a).lineTo(x0 + ux * b, y0 + uy * b)
          }
        }
        // A new path: the one the edge started (moveTo its source) isn't a dash.
        l.gfx.beginPath()
        if (!twoWay(l)) dashes(sx, sy, tx, ty)
        // A two-way link is two edges on one line: one of them draws it, one way only
        // (Victor, 2026-10-23 - both ways at once flickered). Toward the open note while
        // it is new (some neighbour unread): where it is reached from; away from it once
        // all around it is read: where to go from here. Toward a hovered dot.
        else if (linkData.source.id < linkData.target.id) {
          const open = selectedNodeId !== null && touches(l, selectedNodeId)
          const center = open ? selectedNodeId : hoveredNodeId
          const toward = !open || !selectedAllRead
          const centerIsTarget = linkData.target.id === center
          if (toward === centerIsTarget) dashes(sx, sy, tx, ty)
          else dashes(tx, ty, sx, sy)
        }
        l.gfx.stroke({ alpha: l.alpha, width: 1.6 / k, color: l.color })
        l.dashed = true
      } else {
        l.gfx
          .lineTo(tx, ty)
          .stroke({ alpha: l.alpha * (lit ? 1 : 0.6), width: (lit ? 1.6 : 0.6) / currentTransform.k, color: l.color })
      }
"""),
    # Hover: the dot's links light up (white to unread notes, grey to read ones:
    # litColor), the dot itself unchanged; the open dot's links too, the dot keeping its
    # colour (Victor, 2026-10-29 - it turned white, and purple before). The rest keep their
    # look, without the dimming Quartz applies to edges even with focusOnHover off
    # (nodes: quartz.layout.ts).
    ("alpha = l.active ? 1 : 0.2",
     "alpha = 1"),
    ('l.color = l.active ? computedStyleMap["--gray"] : computedStyleMap["--lightgray"]',
     'l.color = litEdge(l) ? litColor(l) : computedStyleMap["--wiki-edge"]'),
    # The hairlines at rest: --lightgray is near the page's own colour, fine as a light
    # line on dark, gone as a pale one on white (--wiki-edge).
    ('      color: computedStyleMap["--lightgray"],\n',
     '      color: computedStyleMap["--wiki-edge"],\n'),
    ("""      tweenGroup.add(new Tweened<Graphics>(n.gfx, tweenGroup).to({ alpha }, 200))""",
     """      // Repainted, not tinted (a tint multiplies, and can't brighten a grey dot): a dot
      // turns grey once its note is read (isSeen) and its popover closed.
      n.gfx.clear().circle(0, 0, n.radius).fill({ color: n.color })
      tweenGroup.add(new Tweened<Graphics>(n.gfx, tweenGroup).to({ alpha }, 200))"""),
    # A hovered dot's label keeps its size: its lit links say enough, and the growing
    # label shifted the star after it (Victor, 2026-10-23).
    ("const activeScale = defaultScale * 1.1",
     "const activeScale = defaultScale"),
    # Labels stay fully visible at normal zoom and fade out only when zoomed far out.
    ("let scaleOpacity = Math.max((scale - 1) / 3.75, 0)",
     "let scaleOpacity = Math.min(Math.max((scale - 0.5) / 0.5, 0), 1)"),
    # Note popover (note-pane.ts): the full graph is the wiki's main screen. The dot
    # whose note is open stays lit (selectedNodeId) until the popover closes, and
    # so do its edges, whatever the pointer hovers meanwhile.
    ("  let hoveredNodeId: string | null = null\n",
     "  let hoveredNodeId: string | null = null\n"
     "  let selectedNodeId: string | null = null\n"
     "  let selectedAllRead = false // every neighbour of the open note already read\n"
     "  // Every link of the hovered or the open note lights up and moves; its colour tells\n"
     "  // where it leads (Victor, 2026-10-23): bright white to a note not read yet, grey -\n"
     "  // the read dots' colour, discreet - to one already read.\n"
     "  const otherEnd = (l: LinkRenderData, id: string) =>\n"
     "    l.simulationData.source.id === id ? l.simulationData.target.id : l.simulationData.source.id\n"
     "  const touches = (l: LinkRenderData, id: string | null) =>\n"
     "    id !== null && (l.simulationData.source.id === id || l.simulationData.target.id === id)\n"
     "  // Hovering a note not read yet shows only how to reach it from what you know: its\n"
     "  // links with read notes, all white - those coming in from them if any, else those\n"
     "  // going out to them; never a link to another unread note (Victor, 2026-10-23).\n"
     "  let hoverFrom = { id: null as string | null, into: 0 } // read notes linking into it\n"
     "  const readInto = (id: string) => {\n"
     "    if (hoverFrom.id !== id) {\n"
     "      let into = 0\n"
     "      for (const e of linkRenderData)\n"
     "        if (touches(e, id) && isSeen(otherEnd(e, id)) && (e.simulationData.target.id === id || twoWay(e))) into++\n"
     "      hoverFrom = { id, into }\n"
     "    }\n"
     "    return hoverFrom.into\n"
     "  }\n"
     "  const hoverLit = (l: LinkRenderData, h: string) => {\n"
     "    if (!touches(l, h)) return false\n"
     "    if (isSeen(h)) return true\n"
     "    if (!isSeen(otherEnd(l, h))) return false\n"
     "    return readInto(h) === 0 || l.simulationData.target.id === h || twoWay(l)\n"
     "  }\n"
     "  const litEdge = (l: LinkRenderData) =>\n"
     "    touches(l, selectedNodeId) || (hoveredNodeId !== null && hoverLit(l, hoveredNodeId))\n"
     "  const litColor = (l: LinkRenderData) => {\n"
     "    // Seen from the hovered note when the pointer is on one, else from the open one.\n"
     "    const hovered = hoveredNodeId !== null && hoverLit(l, hoveredNodeId)\n"
     "    if (hovered && !isSeen(hoveredNodeId!)) return computedStyleMap[\"--dark\"]\n"
     "    const from = hovered ? hoveredNodeId! : selectedNodeId!\n"
     "    return isSeen(otherEnd(l, from)) ? computedStyleMap[\"--wiki-seen\"] : computedStyleMap[\"--dark\"]\n"
     "  }\n"
     "  // A→B with B→A too: Quartz keeps them as two edges on the same line.\n"
     "  let edgeKeys: Set<string> | null = null\n"
     "  const twoWay = (l: LinkRenderData) => {\n"
     "    edgeKeys ??= new Set(linkRenderData.map((e) => `${e.simulationData.source.id}\\n${e.simulationData.target.id}`))\n"
     "    return edgeKeys.has(`${l.simulationData.target.id}\\n${l.simulationData.source.id}`)\n"
     "  }\n"
     "  // Only a label whose look changed (labelLook): a style set again, even the same, has\n"
     "  // Pixi draw the text anew, and every star in the room did that to every label.\n"
     "  const restyleLabel = (n: NodeRenderData & { look?: LabelLook }) => {\n"
     "    const look = labelLook(n.simulationData.id)\n"
     "    if (look === n.look) return\n"
     "    n.look = look\n"
     "    const { fill, stroke } = labelStyle(look, computedStyleMap)\n"
     "    n.label.style.fill = fill\n"
     "    n.label.style.stroke = stroke\n"
     "  }\n"),
    ('import { D3Config } from "../Graph"',
     'import { D3Config } from "../Graph"\n'
     'import "./tooltip.js"\n'
     'import { BadgeColors, EditPencil, NoteBadge, loadBadges, loadWikiMeta, makeBadge } from "./graph-badges"\n'
     'import { COMET_MS, DotShine, FLASH_MS, TakeawayColors, TakeawayMark, CHEVRON_HIT_RADIUS, baselineOf, drawAim, drawChevrons, drawComet, drawFlash, framingPan, hoverGlow, nextStarCue } from "./graph-takeaway"\n'
     'import { PaneGraph, connectGraph, dayFilter, disconnectGraph, dotSeen, goToSource, dotShine, graphDrew, graphFrozen, greyPastDays, isEdited, isFollowed, isSeen, noteDays, onHostMachine, doneBadge, quietBadge, resetSeen, roundBadge, saveView, savedView, setFollowed, setGraphFrozen, setShowHome, shineOf, showHome, showNoGraphNotice, starMode, starrersBadge, starsReadOnly, starsSettled, starsWon, toggleNote, toggleStar, toggleTakeaway, warmNote } from "./note-pane"\n'
     '// The outline of a shining note\'s yellow label, over its burst, in --wiki-outline: black\n'
     '// on dark, the page colour on light. Every other\n'
     '// label has the same outline, invisible: an outline widens the text, and a label\n'
     '// gaining one when starred jumped down and pushed its star away (Victor, 2026-10-23).\n'
     'const SHINING_LABEL_STROKE = { color: "#000000", width: 2.5, join: "round" as const }\n'
     'const PLAIN_LABEL_STROKE = { ...SHINING_LABEL_STROKE, alpha: 0 }\n'
     '// A shining note\'s label is gold until its note is read here, then the grey of a read\n'
     '// dot, outlined still over its faded burst (Victor, 2026-12-04).\n'
     'type LabelLook = "plain" | "gold" | "read"\n'
     '// The name under the pointer is gold too: it is the star\'s label (Victor, 2026-12-16).\n'
     'let labelHovered: string | null = null\n'
     'const labelLook = (id: SimpleSlug): LabelLook =>\n'
     '  id === labelHovered ? "gold" : shineOf(id) > 0 ? (dotSeen(id) ? "read" : "gold") : "plain"\n'
     'const LABEL_FILL = { plain: "--dark", gold: "--wiki-takeaway-text", read: "--wiki-seen" } as const\n'
     'const labelStyle = (look: LabelLook, css: { [name: string]: string }) => ({\n'
     '  fill: css[LABEL_FILL[look]],\n'
     '  stroke: look === "plain" ? PLAIN_LABEL_STROKE : { ...SHINING_LABEL_STROKE, color: css["--wiki-outline"] },\n'
     '})\n'
     '// Pixi has no CSS variables, so a theme switch draws the full graph anew; this keeps\n'
     '// its dots and view, so all that changes is the colours.\n'
     'let keepLayout = false\n'
     'let keptLayout: { spots: Map<string, { x: number; y: number }>; view: { x: number; y: number; k: number } } | null = null'),
    # PixiJS listens for pointermove on the whole document, so a pointer over the note
    # popover still lit the dot under it (Victor, 2026-10-14). Only a move over the canvas
    # reaches the dots; leaving it for the popover is the canvas's own pointerleave, which
    # unlights the dot. A move Pixi replays on document while the layout settles counts
    # where the pointer actually is.
    ("""  graph.appendChild(app.canvas)
""",
     """  graph.appendChild(app.canvas)
  const pixiEvents = app.renderer.events as unknown as { _onPointerMove: (e: PointerEvent) => void }
  const pixiMove = pixiEvents._onPointerMove
  document.removeEventListener("pointermove", pixiMove, true)
  pixiEvents._onPointerMove = (e: PointerEvent) => {
    const over = e.target === document ? document.elementFromPoint(e.clientX, e.clientY) : e.target
    if (over === app.canvas) pixiMove(e)
  }
  document.addEventListener("pointermove", pixiEvents._onPointerMove, true)
"""),
    # Hovering a dot fetches its note ahead of the click (note-pane.ts).
    ("    hoveredNodeId = newHoveredId\n",
     "    hoveredNodeId = newHoveredId\n"
     "    if (newHoveredId !== null) warmNote(newHoveredId as SimpleSlug)\n"),
    # A click opens the dot's note in the popover, or closes it on the open dot;
    # the graph stays where it is.
    ("""            const targ = resolveRelative(fullSlug, node.id)
            window.spaNavigate(new URL(targ, window.location.toString()))""",
     """            toggleNote(node.id)"""),
    ("""      node.gfx.on("click", () => {
        const targ = resolveRelative(fullSlug, node.simulationData.id)
        window.spaNavigate(new URL(targ, window.location.toString()))""",
     """      node.gfx.on("click", () => {
        toggleNote(node.simulationData.id)"""),
    # The full graph answers the popover: which dot is open, and which one a link in
    # the note points at. That one lights up with the selected dot and the edge
    # between them, as when hovering a dot. It rings the dot of the note the trainer
    # has open (Follow), and tells where every dot and its label are on screen (the
    # popover opens over the fewest unread ones).
    ("""  let stopAnimation = false
""",
     """  const isGlobal = graph.classList.contains("global-graph-container")
  const paneGraph: PaneGraph = {
    select(id) {
      selectedNodeId = id
      hoverFrom = { id: null, into: 0 } // a note just read changes what links into others
      selectedAllRead =
        id !== null &&
        linkRenderData.every((l) => !touches(l, id) || isSeen(otherEnd(l, id)))
      for (const n of nodeRenderData) n.color = color(n.simulationData)
      if (!dragging) renderPixiFromD3()
    },
    highlight(id) {
      hoveredNodeId = id
      const pair = new Set([id, selectedNodeId])
      for (const l of linkRenderData) {
        const { source, target } = l.simulationData
        l.active = id !== null && pair.has(source.id) && pair.has(target.id)
      }
      for (const n of nodeRenderData) n.active = id !== null && pair.has(n.simulationData.id)
      if (!dragging) renderPixiFromD3()
    },
    ring(id) {
      const ringed = nodeRenderData.find((n) => n.simulationData.id === id) ?? null
      if (ringed !== ringedNode) wake()
      ringedNode = ringed
    },
    shine() {
      const takeaways = new Set<string>()
      const shining = new Set<string>()
      const levels: Record<string, number> = {}
      const now = performance.now()
      const settled = starsSettled()
      for (const n of nodeRenderData) {
        const d = dotShine(n.simulationData.id)
        const id = n.simulationData.id
        const total = d.count + (d.takeaway ? 1 : 0)
        const before = shownTotal.get(id) ?? 0
        shownTotal.set(id, total)
        const flying = comets.find((c) => c.id === id)
        if (flying) flying.d = d // lands with the latest count
        else if (shownOnce && total > before && n.simulationData.x !== undefined) {
          // From above the window, a little left of the dot, in graph units.
          const { x: tx, y: ty, k } = currentTransform
          comets.push({ id, d, start: now, sx: n.simulationData.x! + width / 2 - 140 / k, sy: (-40 - ty) / k })
        }
        if (d.takeaway) takeaways.add(n.simulationData.id)
        if (d.level > 0) {
          shining.add(n.simulationData.id)
          levels[n.simulationData.id] = d.level
        }
        if (!comets.some((c) => c.id === id)) n.takeaway?.set(d) // else on impact
        n.color = color(n.simulationData)
        restyleLabel(n)
      }
      starredIds = takeaways
      if (settled) shownOnce = true
      if (!dragging) renderPixiFromD3()
      // The canvas has no DOM: what it shows as starred, which dots draw a star beside
      // them and what each reads, and which ones shine, readable from a test.
      const ids = (keep: (n: NodeRenderData) => boolean) =>
        JSON.stringify(nodeRenderData.filter(keep).map((n) => n.simulationData.id))
      graph.dataset.takeaways = ids((n) => takeaways.has(n.simulationData.id))
      graph.dataset.starsShown = ids((n) => n.takeaway?.starShown ?? false)
      graph.dataset.mine = ids((n) => n.takeaway?.ownShown ?? false)
      graph.dataset.shining = ids((n) => shining.has(n.simulationData.id))
      graph.dataset.levels = JSON.stringify(levels)
      graph.dataset.stars = JSON.stringify(
        Object.fromEntries(
          nodeRenderData.filter((n) => n.takeaway?.starShown).map((n) => [n.simulationData.id, n.takeaway!.starText]),
        ),
      )
    },
    dots() {
      const rect = app.canvas.getBoundingClientRect()
      return nodeRenderData.map((n) => {
        const box = n.gfx.getBounds()
        let { minX, minY, maxX, maxY } = box
        if (n.label.alpha > 0.3) {
          const label = n.label.getBounds()
          minX = Math.min(minX, label.minX)
          minY = Math.min(minY, label.minY)
          maxX = Math.max(maxX, label.maxX)
          maxY = Math.max(maxY, label.maxY)
        }
        return {
          id: n.simulationData.id,
          left: rect.left + minX,
          top: rect.top + minY,
          right: rect.left + maxX,
          bottom: rect.top + maxY,
        }
      })
    },
    dotAt(slug) {
      const n = nodeRenderData.find((n) => n.simulationData.id === slug)
      if (!n) return null
      const rect = app.canvas.getBoundingClientRect()
      const { minX, minY, maxX, maxY } = n.gfx.getBounds()
      return { x: rect.left + (minX + maxX) / 2, y: rect.top + (minY + maxY) / 2, r: (maxX - minX) / 2 }
    },
    redraw() {
      wake()
    },
  }
  if (isGlobal) connectGraph(paneGraph)

  let stopAnimation = false
"""),
    ("""  return () => {
    stopAnimation = true
    app.destroy()
  }""",
     """  return () => {
    stopAnimation = true
    clearTimeout(restTimer)
    document.removeEventListener("visibilitychange", backInView)
    if (isGlobal) disconnectGraph(paneGraph)
    // Not before the first layout ends: frozen halfway, it would never finish, nor fit.
    if (isGlobal && keepLayout && laidOut) {
      keptLayout = {
        spots: new Map(graphData.nodes.map((n) => [n.id, { x: n.x!, y: n.y! }])),
        view: currentTransform,
      }
    }
    app.destroy()
  }"""),
    # No WebGL nor WebGPU (graphics acceleration off, a remote desktop, a blocklisted GPU):
    # Pixi 8 has no canvas fallback, so app.init throws "CanvasRenderer is not yet
    # implemented". The hidden small graph is drawn first, and its throw ended this
    # handler before the full graph opened: the participant was left on the bare Quartz
    # page, unscrollable (Victor, 2026-11-13). The small graph's failure is now ignored,
    # and the full one's says what to turn on instead.
    ("""  await renderLocalGraph()
""",
     """  await renderLocalGraph().catch(() => {}) // no WebGL: the full graph says so below
"""),
    # One full graph at a time (Victor, 2026-12-18: a star clicked on the graph stayed
    # hollow until a reload, and the next click starred it again). A render registers its
    # cleanup only once drawn, after awaiting Pixi; a re-render asked for meanwhile (a
    # resize, the theme, the trainer's day tick, Reset) cleaned up everything but it, so
    # both finished: two canvases, and the stars' changes went to whichever connected
    # last (note-pane.ts connectGraph), not always the one on screen. Now each render
    # waits for the one in flight, cleans it up, and only the latest asked draws.
    ("""let globalGraphCleanups: (() => void)[] = []
""",
     """let globalGraphCleanups: (() => void)[] = []
let globalRenderAsked = 0 // renderGlobalGraph calls so far: only the latest draws
let globalRendering: Promise<void> = Promise.resolve() // the render in flight, if any
"""),
    ("""  async function renderGlobalGraph() {
    const slug = getFullSlug(window)
""",
     """  async function renderGlobalGraph() {
    const asked = ++globalRenderAsked
    await globalRendering
    if (asked !== globalRenderAsked) return // a later call draws instead
    cleanupGlobalGraphs() // the one that was in flight when this was asked for, too
    let drawn = () => {}
    globalRendering = new Promise<void>((resolve) => (drawn = resolve))
    try {
      await drawGlobalGraph()
    } finally {
      drawn()
    }
  }

  async function drawGlobalGraph() {
    const slug = getFullSlug(window)
"""),
    ("""        globalGraphCleanups.push(await renderGraph(graphContainer, slug))
""",
     """        try {
          globalGraphCleanups.push(await renderGraph(graphContainer, slug))
        } catch (err) {
          showNoGraphNotice(err)
        }
"""),
    # The full graph is always open: rendered on every page load, re-rendered to fit a
    # resized window, and neither Esc, a click outside it nor Ctrl+G closes it.
    ("      registerEscapeHandler(container, hideGlobalGraph)\n", ""),
    ("anyGlobalGraphOpen ? hideGlobalGraph() : renderGlobalGraph()",
     "if (!anyGlobalGraphOpen) void renderGlobalGraph()"),
    ("""  document.addEventListener("keydown", shortcutHandler)
""",
     """  document.addEventListener("keydown", shortcutHandler)
  void renderGlobalGraph()
  let resizeTimer = 0
  const refit = () => {
    clearTimeout(resizeTimer)
    resizeTimer = window.setTimeout(() => {
      cleanupGlobalGraphs()
      keepLayout = false
      void renderGlobalGraph()
    }, 250)
  }
  window.addEventListener("resize", refit)
  window.addCleanup(() => window.removeEventListener("resize", refit))
  const recolour = () => {
    keepLayout = true
    refit()
  }
  document.addEventListener("themechange", recolour)
  window.addCleanup(() => document.removeEventListener("themechange", recolour))
  // The trainer ticked other days (note-pane.ts): other dots, so a layout of their own.
  const redraw = () => {
    saveView(null)
    cleanupGlobalGraphs()
    keepLayout = false
    void renderGlobalGraph()
  }
  document.addEventListener("wikidaychange", redraw)
  window.addCleanup(() => document.removeEventListener("wikidaychange", redraw))
  // Dragged dots and zoom back to the start: a fresh render lays the graph out the
  // same way every time (d3 seeds the positions deterministically).
  for (const container of containers) {
    if (container.querySelector(".graph-reset")) continue
    const reset = document.createElement("button")
    reset.className = "graph-reset"
    reset.textContent = "⟲ Reset layout"
    // Only while the graph is not frozen: frozen, no dot can have been dragged (Victor, 2026-12-09).
    reset.hidden = graphFrozen()
    reset.addEventListener("click", () => {
      saveView(null) // back to fitting the whole graph in the window
      cleanupGlobalGraphs()
      void renderGlobalGraph()
    })
    // A row with a checkbox, for the settings that stay on or off (Victor, 2026-10-29): the
    // box after the label, every box of the menu in one column (Victor, 2026-12-11).
    const checkboxPill = (className: string, label: string, checked: boolean, onChange: (on: boolean) => void) => {
      const pill = document.createElement("label")
      pill.className = className
      const box = Object.assign(document.createElement("input"), { type: "checkbox", checked })
      box.addEventListener("change", () => onChange(box.checked))
      pill.append(Object.assign(document.createElement("span"), { textContent: label }), box)
      return pill
    }
    // Next to it, Show Home shows or hides the Home dot: it links to every note,
    // so it pulls the graph into a star and hides the clusters (Victor, 2026-10-09).
    const home = checkboxPill("graph-reset graph-home", "Show Home", showHome(), (on) => {
      saveView(null) // the layout changes: the view left on the old one means nothing
      setShowHome(on)
      cleanupGlobalGraphs()
      void renderGlobalGraph()
    })
    // Right of Home: forget which notes were read here, so every dot is white again.
    const resetSeenPill = document.createElement("button")
    resetSeenPill.className = "graph-reset graph-reset-seen"
    resetSeenPill.textContent = "↺ Reset seen nodes"
    resetSeenPill.addEventListener("click", () => {
      resetSeen()
      cleanupGlobalGraphs()
      void renderGlobalGraph()
    })
    // Last in the menu, folded until clicked: "Sources" ("How is this generated? · 18:26",
    // then "Generated at 18:26", until 2026-12-11), unfolding into what the wiki was
    // written from, and under it when the site was built, "Generated on 11 Dec, 18:26" (top-right, unfolding on hover, until 2026-12-09; a line along the
    // bottom until 2026-10-21). The list says the sentences were written by an LLM, not
    // which one ("GPT-generated from:" until 2026-12-18). Most telling first: what was said, the
    // notes, the slides; the Zoom chat only on a day a note cites it. A source the
    // participant page shows is a link to it there (note-pane.ts goToSource).
    const sources = document.createElement("details")
    sources.className = "graph-sources"
    const sourcesTitle = Object.assign(document.createElement("summary"), { textContent: "Sources" })
    const sourcesLead = Object.assign(document.createElement("div"), { className: "graph-sources-lead", textContent: "LLM-generated from:" })
    const sourcesList = document.createElement("ul")
    const sourcesBuilt = Object.assign(document.createElement("div"), { className: "graph-sources-built" })
    sources.append(sourcesTitle, sourcesLead, sourcesList, sourcesBuilt)
    const listSources = (zoomChat: boolean) => {
      const list: [string, string?][] = [
        ["the voice transcription"],
        ["the written notes (.txt)", "notes"],
        ["slides viewed", "seen-slides"],
        ["any web page opened during training", "links"],
        ["opened files from Git", "files"],
        ["screenshots"],
        ["the agenda (.docx)"],
        ["questions asked to the agent by voice"],
      ]
      if (zoomChat) list.push(["Zoom chat"])
      list.push(["played shorts 🤣", "shorts"], ["fact-checked vs Internet"])
      sourcesList.replaceChildren(...list.map(([source, where]) => {
        const li = document.createElement("li")
        if (!where || location.protocol === "file:") return Object.assign(li, { textContent: source })
        const a = Object.assign(document.createElement("a"), { textContent: source, href: "#" })
        a.dataset.go = where
        a.addEventListener("click", (e) => {
          e.preventDefault()
          goToSource(where)
        })
        li.append(a)
        return li
      }))
    }
    listSources(false)
    void loadWikiMeta(slug).then((meta) => {
      listSources(!!meta.zoom_chat)
      const built = meta.built_at ? new Date(meta.built_at) : null
      if (!built || isNaN(built.getTime())) return
      const time = built.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
      const day = built.toLocaleDateString([], { day: "numeric", month: "short" })
      sourcesBuilt.textContent = `Generated on ${day}, ${time}`
    })
    // Top-left: whose workshop this is - the session's title (the site's, as
    // "AI@Client", from the sidebar's page title) and the trainer (Victor, 2026-10-29).
    const sessionTitle = document.querySelector(".page-title a")?.textContent?.trim()
    const title = Object.assign(document.createElement("div"), {
      className: "graph-session-title",
      textContent: [sessionTitle, "Victor Rentea"].filter(Boolean).join(" · "),
    })
    // Last of the pills that are always there: Movable nodes (the negation of
    // note-pane.ts graphFrozen), unticked unless the reader ticked it. The dots stay where
    // they are either way; ticked, they can be dragged and the graph is drawn every frame
    // again (Victor, 2026-12-11: was "Freeze graph (CPU--)", ticked by default; "Dynamic
    // Graph (CPU++)" until 2026-12-18).
    const freeze = checkboxPill("graph-reset graph-freeze", "Movable nodes (CPU++)", !graphFrozen(), (dynamic) => {
      const on = !dynamic
      setGraphFrozen(on)
      reset.hidden = on
      keepLayout = true
      cleanupGlobalGraphs()
      keepLayout = false
      void renderGlobalGraph()
    })
    freeze.dataset.tip = "Drag the dots around; costs CPU"
    // All of them one under the other, a menu drawn out of the left edge (Victor,
    // 2026-12-09 - a row of pills along the bottom until then, which a narrow window cut
    // off; one panel, not a column of pills, since 2026-12-11). The same in the
    // participant page's Wiki tab as on its own (listed under that page's Wiki row
    // 2026-12-09..11). Reset layout comes after Movable nodes, the tick that decides
    // whether it shows. Tooltips only where the label can't say it (Victor, 2026-12-11).
    const menu = document.createElement("nav")
    menu.className = "graph-menu"
    menu.append(home, resetSeenPill, freeze, reset)
    container.append(title, menu)
    // Only on the trainer's machine, right of Home: the notes he opens here are the ones
    // his participants' Follow rings in yellow (Victor, 2026-10-16), while ticked: unticked,
    // he browses without them seeing (Victor, 2026-10-29).
    if (onHostMachine()) {
      const followed = checkboxPill("graph-followed", "Follow me", isFollowed(), setFollowed)
      menu.append(followed)
    }
    // Last in the row: how many participants starred at least one note, confetti each
    // time one more does, to draw in the rest of the room (note-pane.ts; Victor, 2026-11-09).
    const starrers = starrersBadge()
    menu.append(starrers)
    // The trainer's only, after it: 20 s counting down, back to 20 with each new starrer
    // (note-pane.ts quietBadge; Victor, 2026-12-16).
    menu.append(quietBadge())
    // The trainer's only, after it: how many clicked Done (🏁) looking through the wiki -
    // a count of users, so it sits next to the starrers (note-pane.ts doneBadge).
    const done = doneBadge()
    menu.append(done)
    // The trainer's only, after it: whether the room sees everyone's stars or only their
    // own (note-pane.ts roundBadge).
    const round = roundBadge()
    menu.append(round)
    // After it, for a wiki of two days or more (known once the notes' index has loaded):
    // the trainer's "White previous days" (note-pane.ts dayFilter).
    const day = dayFilter([])
    menu.append(day)
    // Near the bottom, right above "Sources" (Victor, 2026-12-11 - after the
    // settings until then): the wiki to take home (daemon/wiki/downloads.py) -
    // the site as it looks, to open from disk, and the vault for Obsidian, a
    // pair: "⤓ HTML" "⤓ Obsidian" (Victor, 2026-10-23; "⤓ for Obsidian" until 2026-12-11). The files sit in the site's downloads/ folder, next to its script.
    const siteRoot = document.querySelector<HTMLScriptElement>('script[src$="postscript.js"]')?.src ?? location.href
    // Not in a downloaded copy opened from disk: it has no downloads/ of its own.
    for (const [label, file] of location.protocol === "file:" ? [] : [
      ["⤓ HTML", "wiki-site.zip"],
      ["⤓ Obsidian", "wiki-obsidian.zip"],
    ]) {
      const a = Object.assign(document.createElement("a"), { className: "graph-reset graph-download", textContent: label })
      a.href = new URL(`downloads/${file}`, siteRoot).href
      a.download = file
      menu.append(a)
    }
    menu.append(sources)
    void fetchData.then((index) => {
      const wikiDays = new Set(Object.values(index).flatMap((details) => noteDays(details.content)))
      dayFilter([...wikiDays].sort((a, b) => a - b))
    })
  }
"""),
    # Without Home, which tied every note to the middle, the notes drift past the
    # window's edges: a light pull towards the centre keeps the whole graph in view.
    ("""    .force("collide", forceCollide<NodeData>((n) => nodeRadius(n) + 14).iterations(3))
""",
     """    .force("collide", forceCollide<NodeData>((n) => nodeRadius(n) + 14).iterations(3))
  if (graph.classList.contains("global-graph-container") && !showHome()) {
    simulation.force("x", forceX<NodeData>().strength(0.12)).force("y", forceY<NodeData>().strength(0.12))
  }
  const redrawn = graph.classList.contains("global-graph-container") ? keptLayout : null
  if (redrawn) {
    keptLayout = null
    for (const n of graphData.nodes) Object.assign(n, redrawn.spots.get(n.id))
    simulation.alpha(0)
  }
  let laidOut = redrawn !== null
  simulation.on("end.laidOut", () => (laidOut = true))
  // Frozen (the "Movable nodes" pill unticked, the default; note-pane.ts graphFrozen): the dots
  // stand still - no simulation, no dragging - and nothing else changes in what the
  // graph shows (Victor, 2026-11-13). A live graph draws a frame after every frame for
  // as long as the wiki is open, its simulation long at rest. Frozen, the layout is
  // worked out in one go before the first frame (by the loop's start, below), and
  // frames are drawn only as needed (the loop's end):
  // - at full rate while something changes: wake(ms) asks for the next frame and for
  //   ms more of them (the hover tweens), and a comet's flight keeps them coming;
  // - a few a second while all that moves is what moves on its own - the shining
  //   notes' turning bursts, the lit edges' dashes, the Follow ring, a pencil, the next
  //   star's cue - slow things, drawn as often as it takes to look the same;
  // - none at all once nothing moves.
  const frozen = graphFrozen()
  if (frozen) simulation.stop() // before its first tick
  const SETTLE_MS = 300 // the hover tweens run 200 ms
  let awakeUntil = 0
  let changed = false // since the last frame: all of it is drawn again, not only what moves
  let looping = false // a frame is on its way
  let started = false // all is built: frames may be asked for
  let restTimer = 0 // frozen: the wait until the next frame of what moves on its own
  let moving = 0 // this frame: the fastest of what moves on its own, in screen px a second
  const wake = (ms = 0) => {
    awakeUntil = Math.max(awakeUntil, performance.now() + ms)
    changed = true
    if (!started || (looping && !restTimer)) return
    clearTimeout(restTimer)
    restTimer = 0
    looping = true
    requestAnimationFrame(animate)
  }
"""),
    ("""  forceRadial,
  zoomIdentity,""",
     """  forceRadial,
  forceX,
  forceY,
  zoomIdentity,"""),
    # Best fit (Victor, 2026-10-12): once the layout settles, the full graph zooms and pans so
    # every dot and label is in the frame — embedded in a talk page, its edges fell outside.
    # Once per render: a dot dragged later must not make the whole view jump. Only without
    # a view the reader left (note-pane.ts savedView): a reload puts that one back at once
    # and stays put, it never zooms out on its own (Victor, 2026-10-21).
    ("""  if (enableZoom) {
    select<HTMLCanvasElement, NodeData>(app.canvas).call(
      zoom<HTMLCanvasElement, NodeData>()
""",
     """  const zoomBehavior = zoom<HTMLCanvasElement, NodeData>()
  if (enableZoom) {
    select<HTMLCanvasElement, NodeData>(app.canvas).call(
      zoomBehavior
"""),
    ("""  if (isGlobal) connectGraph(paneGraph)
""",
     """  const keptView = isGlobal && enableZoom ? (redrawn?.view ?? savedView()) : null
  let fit = () => {} // zooms and pans to the best fit, once (below)
  if (isGlobal && enableZoom) {
    // The wheel zooms; a double-click doesn't (Victor, 2026-10-23): it opened a note and
    // zoomed in on it at once. d3 binds it on the canvas, as "dblclick.zoom".
    select<HTMLCanvasElement, NodeData>(app.canvas).on("dblclick.zoom", null)
    zoomBehavior.on("zoom.remember", (e: { transform: { x: number; y: number; k: number }; sourceEvent: unknown }) => {
      if (e.sourceEvent) saveView(e.transform) // the reader's own wheel, pinch or drag
    })
    if (keptView) {
      select<HTMLCanvasElement, NodeData>(app.canvas).call(
        zoomBehavior.transform,
        zoomIdentity.translate(keptView.x, keptView.y).scale(keptView.k),
      )
    }
    let fitted = keptView !== null
    fit = () => {
      if (fitted || stopAnimation) return
      fitted = true
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
      for (const n of nodeRenderData) {
        const { x, y } = n.simulationData
        if (x === undefined || y === undefined) continue
        const half = Math.max(n.radius, (n.label?.width ?? 0) / 2)
        x0 = Math.min(x0, x + width / 2 - Math.max(half, n.radius + 14))   // the picture left of the dot
        x1 = Math.max(x1, x + width / 2 + Math.max(half + 14, n.radius + 24))   // the badges, and the star after the label
        y0 = Math.min(y0, y + height / 2 - n.radius - 14)   // the badge sits above the dot
        y1 = Math.max(y1, y + height / 2 + n.radius + 2 + (n.label?.height ?? 0))
      }
      if (!isFinite(x0)) return
      const pad = 24
      const k = Math.min((width - 2 * pad) / (x1 - x0), (height - 2 * pad) / (y1 - y0), 1.6)
      const to = zoomIdentity.translate(width / 2 - k * (x0 + x1) / 2, height / 2 - k * (y0 + y1) / 2).scale(k)
      const from = currentTransform
      const start = performance.now()
      const step = (now: number) => {
        if (stopAnimation) return
        const t = frozen ? 1 : Math.min((now - start) / 450, 1) // frozen: there at once
        const e = t * (2 - t)
        const lerp = (a: number, b: number) => a + (b - a) * e
        select<HTMLCanvasElement, NodeData>(app.canvas).call(
          zoomBehavior.transform,
          zoomIdentity.translate(lerp(from.x, to.x), lerp(from.y, to.y)).scale(lerp(from.k, to.k)),
        )
        if (t < 1) requestAnimationFrame(step)
      }
      if (frozen) step(start)
      else requestAnimationFrame(step)
    }
    simulation.on("end.fit", fit)
  }
  if (isGlobal) connectGraph(paneGraph)
"""),
    # Home off (the default): the full graph leaves out its dot and every edge to it.
    ("""  const links: SimpleLinkData[] = []
  const tags: SimpleSlug[] = []
""",
     """  if (graph.classList.contains("global-graph-container") && !showHome()) {
    data.delete("Home" as SimpleSlug)
  }
  // Two days or more on the full graph: the notes taught only before the latest of them
  // shine grey, not gold (graph-takeaway.ts setPast; Victor, 2026-11-17) - unless the
  // trainer unticked "White previous days" (note-pane.ts greyPastDays; 2026-11-20).
  const pastDay = new Set<string>()
  if (graph.classList.contains("global-graph-container")) {
    const taughtOn = new Map([...data].map(([id, details]) => [id, noteDays(details.content)]))
    const litDays = new Set([...taughtOn.values()].flat())
    const latest = Math.max(...litDays)
    if (litDays.size >= 2 && greyPastDays()) {
      for (const [id, taught] of taughtOn) if (taught.length > 0 && !taught.includes(latest)) pastDay.add(id)
    }
    // The canvas has no DOM: which dots shine grey, readable from a test.
    graph.dataset.pastDay = [...pastDay].sort().join(",")
  }
  const links: SimpleLinkData[] = []
  const tags: SimpleSlug[] = []
"""),
    # Names don't sit on each other (Victor, 2026-10-23): besides keeping the dots apart,
    # the layout pushes apart any two boxes that overlap, each the dot with its label
    # under it, the badge above it and the star after the name. The labels' sizes are
    # known once they are drawn, before the first tick; until then a dot is its own box.
    ("""  const simulation: Simulation<NodeData, LinkData> = forceSimulation<NodeData>(graphData.nodes)
""",
     """  const labelSize = new Map<string, { w: number; h: number }>()
  const labelBoxes = (() => {
    let nodes: NodeData[] = []
    // Each dot's radius, worked out once: nodeRadius() counts its links among all of
    // them, and this asks for it for every pair of dots on every tick - most of the
    // 0.2 s the layout of 50 notes took when done in one go (Freeze graph, below).
    const radii = new Map<string, number>()
    const radiusOf = (n: NodeData) => radii.get(n.id) ?? radii.set(n.id, nodeRadius(n)).get(n.id)!
    const force = (alpha: number) => {
      const box = (n: NodeData) => {
        const r = radiusOf(n)
        const size = labelSize.get(n.id) ?? { w: 2 * r, h: 0 }
        const half = Math.max(r + 8, size.w / 2 + 8) // the star after the name
        return { l: n.x! - half, r: n.x! + half, t: n.y! - r - 8, b: n.y! + r + 2 + size.h }
      }
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i]
        if (a.x === undefined || a.y === undefined) continue
        const ba = box(a)
        for (let j = i + 1; j < nodes.length; j++) {
          const c = nodes[j]
          if (c.x === undefined || c.y === undefined) continue
          const bc = box(c)
          const ox = Math.min(ba.r, bc.r) - Math.max(ba.l, bc.l) + 2
          const oy = Math.min(ba.b, bc.b) - Math.max(ba.t, bc.t) + 2
          if (ox <= 0 || oy <= 0) continue
          // Apart along the shorter overlap, half each, moved outright: as a velocity
          // it was damped away and the links pulled the names back on each other.
          const k = Math.min(1, alpha * 10)
          if (ox < oy) {
            const s = (a.x! < c.x! ? -1 : 1) * ox * k
            a.x = a.x! + s / 2
            c.x = c.x! - s / 2
          } else {
            const s = (a.y! < c.y! ? -1 : 1) * oy * k
            a.y = a.y! + s / 2
            c.y = c.y! - s / 2
          }
          Object.assign(ba, box(a))
        }
      }
    }
    force.initialize = (ns: NodeData[]) => (nodes = ns)
    return force
  })()
  const simulation: Simulation<NodeData, LinkData> = forceSimulation<NodeData>(graphData.nodes)
"""),
    ("""    .force("collide", forceCollide<NodeData>((n) => nodeRadius(n) + 14).iterations(3))
  if (graph.classList""",
     """    .force("collide", forceCollide<NodeData>((n) => nodeRadius(n) + 14).iterations(3))
    .force("labels", labelBoxes)
  if (graph.classList"""),
    ("""    label.scale.set(1 / scale)
""",
     """    label.scale.set(1 / scale)
    labelSize.set(nodeId, { w: label.width, h: label.height })
"""),
    # The hover glow (graph-takeaway.ts hoverGlow) shows while a dot is hovered.
    ("""  function animate(time: number) {
    if (stopAnimation) return
""",
     """  function animate(time: number) {
    if (stopAnimation) return
    // Out of sight - the participant page shows another of its tabs (its display: none
    // leaves this frame's canvas without a box, yet Chrome goes on running its frames:
    // the graph was drawn in full, 60 times a second, on every laptop that had opened
    // the Wiki tab once), or the browser's tab is hidden: nothing is drawn, live or
    // frozen. A look twice a second brings it back; nothing tells the frame it shows again.
    if (document.hidden || app.canvas.getClientRects().length === 0) {
      Ticker.system.stop() // Pixi's own (the loop's start, below): a live graph's runs every frame
      restTimer = window.setTimeout(() => {
        restTimer = 0
        requestAnimationFrame(animate)
      }, 500)
      return
    }
    if (!frozen && !Ticker.system.started) Ticker.system.start()
    moving = 0
    hovered.visible = hoveredNodeId !== null
    cometGfx.clear()
    for (const c of [...comets]) {
      const n = nodeRenderData.find((m) => m.simulationData.id === c.id)
      if (!n || n.simulationData.x === undefined) {
        comets.splice(comets.indexOf(c), 1)
        continue
      }
      const nx = n.simulationData.x! + width / 2
      const ny = n.simulationData.y! + height / 2
      const p = (time - c.start) / COMET_MS
      if (p >= 1) {
        comets.splice(comets.indexOf(c), 1)
        n.takeaway?.set(c.d)
        changed = true // a burst that wasn't there has yet to be placed
        flashes.push({ id: c.id, start: time })
        continue
      }
      drawComet(cometGfx, c.sx, c.sy, nx, ny, Math.max(0, p), currentTransform.k, takeawayColors.on)
    }
    for (const f of [...flashes]) {
      const n = nodeRenderData.find((m) => m.simulationData.id === f.id)
      const q = (time - f.start) / FLASH_MS
      if (!n || q >= 1) {
        flashes.splice(flashes.indexOf(f), 1)
        continue
      }
      drawFlash(cometGfx, n.simulationData.x! + width / 2, n.simulationData.y! + height / 2, n.radius, q, takeawayColors.on)
    }
    // Frozen and nothing changed since the last frame: only what moves on its own is
    // drawn again (and what the tweens fade, on their own).
    const resting = frozen && !changed
    changed = false
"""),
    # ── Freeze graph (Victor, 2026-11-13; the state and wake() are with the simulation
    # above, the pill with the others). ──
    # The small graph in Quartz's sidebar is never seen: the full graph covers the whole
    # window for good. It was laid out and drawn 60 times a second all the same, a
    # second WebGL canvas under the first.
    ("""    for (const container of localGraphContainers) {
      localGraphCleanups.push(await renderGraph(container as HTMLElement, slug))
    }
""",
     """    // Never drawn: the full graph covers it for good (patch-graph.py).
"""),
    ('import { Text, Graphics, Application, Container, Circle } from "pixi.js"',
     'import { Text, Graphics, Application, Container, Circle, Ticker } from "pixi.js"'),
    # Whatever restyles the dots draws frames until its tweens end.
    ("""  function renderPixiFromD3() {
""",
     """  function renderPixiFromD3() {
    wake(SETTLE_MS)
"""),
    # While only what moves on its own is drawn, a dot is left where it was - only its
    # burst turns and its pencil breathes - and so is an edge that isn't lit: each was
    # placed, or cleared and built again, on every frame.
    ("""      const { x, y } = n.simulationData
      if (!x || !y) continue
      n.gfx.position.set(x + width / 2, y + height / 2)
""",
     """      const { x, y } = n.simulationData
      if (!x || !y) continue
      if (resting) {
        moving = Math.max(moving, (n.takeaway?.turn(time) ?? 0) * currentTransform.k)
        if (isEdited(n.simulationData.id)) {
          n.pencil.show(true, x + width / 2, y + height / 2, n.radius, time)
          moving = Math.max(moving, 6 * currentTransform.k)
        }
        continue
      }
      n.gfx.position.set(x + width / 2, y + height / 2)
"""),
    ("""    for (const l of linkRenderData) {
      const linkData = l.simulationData
      l.gfx.clear()
""",
     """    for (const l of linkRenderData) {
      const linkData = l.simulationData
      if (resting && !l.dashed && !litEdge(l)) continue
      l.dashed = false
      l.gfx.clear()
"""),
    # A zoom or a pan: a frame per step.
    ("""          currentTransform = transform
""",
     """          currentTransform = transform
          wake()
"""),
    # Frozen, no dot is dragged: a press on one is only ever the click that opens its
    # note. The drag stays bound, so that press still doesn't pan the graph.
    ("""        .on("start", function dragstarted(event) {
          if (!event.active) simulation.alphaTarget(1).restart()
""",
     """        .on("start", function dragstarted(event) {
          dragStartTime = Date.now()
          if (frozen) return
          if (!event.active) simulation.alphaTarget(1).restart()
"""),
    ("""        .on("drag", function dragged(event) {
""",
     """        .on("drag", function dragged(event) {
          if (frozen) return
"""),
    # The loop. Live: a frame after every frame, as Quartz does. Frozen: the layout in
    # one go - as many ticks as the live simulation takes to cool down, with no frame in
    # between - then the best fit at once, and frames as the note with `frozen` says.
    # What moves on its own is slow: a frame for every pixel its fastest part travels
    # on screen shows the same as 60 a second, and no fewer than 20 a second are drawn.
    # Pixi's own ticker goes too: it replayed the last pointer move on every frame, for
    # dots moving under a still pointer, which frozen ones never do.
    ("""    tweens.forEach((t) => t.update(time))
    app.renderer.render(stage)
    requestAnimationFrame(animate)
  }

  requestAnimationFrame(animate)
""",
     """    tweens.forEach((t) => t.update(time))
    app.renderer.render(stage)
    if (isGlobal) graphDrew() // the beam to the open note's popover follows its dot
    if (!frozen || time < awakeUntil || comets.length > 0 || flashes.length > 0) requestAnimationFrame(animate)
    else if (moving > 0) {
      const every = Math.min(Math.max(1000 / moving, 1000 / 60), 50)
      // A timer, then the screen's next frame, up to 17 ms later: 10 ms short of the wait.
      restTimer = window.setTimeout(() => {
        restTimer = 0
        requestAnimationFrame(animate)
      }, every - 10)
    } else looping = false
  }

  Ticker.system.autoStart = !frozen
  if (frozen) {
    Ticker.system.stop()
    if (!redrawn) simulation.tick(Math.ceil(Math.log(simulation.alphaMin()) / Math.log(1 - simulation.alphaDecay())))
    laidOut = true
    fit()
  } else {
    Ticker.system.start()
  }
  // A frame when the browser's tab is back in view, or the GPU gave the canvas back:
  // nothing else would draw a resting graph that came back blank.
  const backInView = () => {
    if (!document.hidden) wake()
  }
  document.addEventListener("visibilitychange", backInView)
  app.canvas.addEventListener("webglcontextrestored", backInView)
  started = true
  wake(SETTLE_MS)
"""),
]

# The "Graph View" heading itself opens the full graph, with the graph icon right
# after the text: the icon alone, in the corner of the small graph, was barely visible.
# The button keeps its global-graph-icon class, which is what graph.inline.ts binds to.
GRAPH_TSX_PATCHES = [
    ("""        <h3>{i18n(cfg.locale).components.graph.title}</h3>
        <div class="graph-outer">
          <div class="graph-container" data-cfg={JSON.stringify(localGraph)}></div>
          <button class="global-graph-icon" aria-label="Global Graph">""",
     """        <h3>
          <button class="global-graph-icon graph-title" aria-label="Open the full graph">
            {i18n(cfg.locale).components.graph.title}"""),
    ("""          </button>
        </div>
        <div class="global-graph-outer">""",
     """          </button>
        </h3>
        <div class="graph-outer">
          <div class="graph-container" data-cfg={JSON.stringify(localGraph)}></div>
        </div>
        <div class="global-graph-outer">"""),
]


def apply(target: pathlib.Path, patches: list[tuple[str, str]]) -> None:
    # Keep Quartz's original next to it, so re-running (after a patch change) starts clean.
    original = target.with_name(target.name + ".orig")
    if not original.exists():
        original.write_text(target.read_text())
    src = original.read_text()
    for old, new in patches:
        count = src.count(old)
        if count != 1:
            sys.exit(f"patch-graph: expected 1 match in {target.name}, found {count}:\n{old}")
        src = src.replace(old, new)
    target.write_text(src)
    print(f"patch-graph: applied {len(patches)} patches to {target}")


apply(path, PATCHES)
apply(path.parents[1] / "Graph.tsx", GRAPH_TSX_PATCHES)
