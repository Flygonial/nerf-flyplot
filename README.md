# FlyPlot

[Tutorial video here.](https://youtu.be/fJ_0J-01QdM)

GUI tools to help measure blaster accuracy from a shot plot. Quantifies plot size, average spread, standard deviation radius, 95% CEP. The `shotplot/` package does the analysis, presets is where data is saved out to, tests contains some AI generated unit tests. Docs is mostly the "superpowers" skill collection that was used to guide Claude development of the refactor and GUI features. A lot of the underlying image processing pipeline, color detection algorithm, and outlier filtering mechanism was written back 2023. Some of the core algo improvements such as homography and all the website features were more Opus 5.5 than myself.

Though the need to annotate a shot plot yourself is still a significant time investment, AI coding tools have made it trivial to create the app I wanted back in 2023. The goal of having automated image processing to quantify shot plot data with respect to a known target size was meant to be accessible. Measuring the hit points yourself and manually churning out an analysis takes way too long, and specialized targets both cost a lot and don't really exist in this form yet. That this is available (and has a lightweight website form) is something I hope is useful for people.

## Gathering data

Set up a camera slightly at an angle from the target, the less the angle the better (as long as it's not in the line of fire or ricochets). Start recording, line up at your intended testing range, use whatever additional blaster stabilization/mounting that you'd like, and shoot at your target. It is recommended to use a camera that can record at 120+ FPS to reliably identify where the shots hit for 200+ FPS blasters in playback. You can fudge it a little bit with how the paper seems to deform or rips/marks that form in it with 60 FPS cameras. Lower FPS blasters obviously gives more leeway.

I use CapCut for plotting where shots land on target in video. I use text boxes for the dots, set it to a supported color for detection, set the text size for the dots/periods "." to be appropriately sized, and make use of the zoom feature to more precisely place them. It's probably not the ideal way to do it, but it is free for Windows users and is relatively simple to use.

This app is designed for analyzing shot plot data recorded from square white paper (taped together with clear tape or on the back is okay) stuck to a wall. It may work in other conditions, but the reliability of shot identification will suffer. In my examples, I've mostly used duct tape on the back side of multiple letter-sized papers, stuck some to extend out the corners, and secured the target to a a surface with tape that is out of the target area. Something more re-usable could be to have a cardboard panel backstop and some velcro, but this very much depends what is acceptable in your living arrangements or available spaces to use.

The point of aim is up to you, the user. I wouldn't recommend making markings on the paper, as they could confuse the color-detection-based shot-detection mechanism, so below or above is recommended (though you may need to adjust your zero for the range you're testing at). A red dot sight (or pinhole iron at the very least) would be ideal for repeatable testing, but is not strictly required.

Some other bits of advice: save a few extra fresh darts to range out/check your sight's zero relative to the point of aim at your intended range. Slightly used darts can help you get a feel for whether your blaster can consistently hit the target at your intended range. This shot plotter's data becomes meaningless if you miss the target entirely: you may need to use more tape and more paper to expand to a bigger target, or get a little bit closer to it.

## Running FlyPlot (if installed locally):

Install the two dependencies:

    pip install opencv-python numpy

Analyse one or more dataset records (a window opens per stage preview; press a key to advance):

    python -m shotplot presets/dbhc_bcar_dzmax_50ft.json

Write results to files instead of opening windows (PNG previews, `<id>_shots.csv`, `<id>_report.txt`):

    python -m shotplot presets/dbhc_bcar_dzmax_50ft.json --headless out

Useful options: `--units in|mm` (report units) and `--compare` (table of all given datasets).

To make a new record, copy a file in `presets/`, then edit the image path, the target width and range, the `setup` notes, and the four corner pixel positions. Record files are plain JSON.

## GUI

    python -m shotplot.gui [IMAGE]

One window: choose the annotated photo, click the 4 corners of the target (scroll over the image to zoom in on the spot under the cursor for precise corners, and scroll back to return to the full view; Space or Ctrl+Z undoes the last corner), enter the target width and height (and optionally the range), then press **Run next** to step through each step. Each step's output appears in the console under the button. The **Dot colour** menu sets the colour sliders for blue, red, green, magenta/pink or cyan dots. The sliders fine-tune the dot colour and minimum dot size, mostly used if the default parameters are not suitable for your plot. **Save record…** writes a dataset record JSON that `python -m shotplot` can re-run, including the statistics once the last step has run.

## Web version

**https://flygonial.github.io/nerf-flyplot/** is the same GUI in the browser. You won't need to install anything. I don't maintain a server or see the images you upload.
