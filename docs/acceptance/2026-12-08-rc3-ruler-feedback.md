# RC-3 ruler — first live check feedback, 2026-12-08

Video game add-on context: the raster chart viewer's measuring ruler over DCS World's RasterCharts.

Tested on `feature/rc3-chart-measuring` at `5ac06389`.

## The user's words

> *"mouse wheel rotation was a bad idea. Remove that functionality all together. (and two finger
> twist.) it's dropped for all the tools.*
> *instead have a yellow circle at each end of ruler - dragging that rotates the ruler, anchor point
> is the other end.*
> *Moving the rules stays same, except when dragging on the yellow spot, then the other end stays
> fixed.*
>
> *Zooming does not work correctly, map zoom and ruler zoom are out of sync, there a factor that is
> not 1.0 in the behaviour."*

## Reading

1. **Rotation by the wheel and by the two-finger twist is removed, for every tool,** including the
   wheel acceleration and momentum (plan U10, U11, U16). This reverses those three decisions. The
   wheel over a tool goes back to zooming the chart, as it does everywhere else.
2. **Rotation is by a yellow circle at each end of the ruler.** Dragging one swings the ruler
   about the *other* end, which stays fixed. This is close to the plan's original end-handle
   rotation, which U9 had dropped.
3. **Moving is unchanged:** a drag anywhere else on the ruler moves it.
4. **Defect: the zoom is out of sync.** When the map zooms, the ruler's km engraving does not
   follow by the same factor. So some factor in the scale calculation is not 1.0, and the scale,
   which is the requirement (U2), is wrong at some or all zooms. To be found before anything else
   is changed.

   Asked what "out of sync" looks like (A: a constant wrong factor at a fixed zoom; B: right at one
   zoom, wrong after zooming; C: lag during the animation only; D: other), the user answered:
   *"A and B. I'll need to measure."* So the error is both a wrong factor and one that changes with
   zoom. The measurement is pending.

   **Withdrawn, same day:** *"Correction, the zooming does work. I got confused by the visual not
   being quite like I expected, but it does work. Visual to be worked on later."* No zoom defect;
   the ruler's look is a later item (U7).

## Consequences for the later tools

- **Compass rose:** with wheel and twist gone, it needs another way to rotate. Presumably a handle
  on its rim, by analogy. To ask.
- **Harppi:** "the wheel sets km" (H-spec) is not rotation, so it is not covered by "wheel rotation
  dropped". Whether it stands is to be confirmed when that stage is planned.
