# Checking against the original MATLAB

This runs version 2's original calculations on the sample files, so version 4 can be compared with real MATLAB output. You need a web browser and a free MathWorks account. You do not need to know MATLAB.

## Run it

1. Go to [matlab.mathworks.com](https://matlab.mathworks.com), sign in, and choose **Open MATLAB Online**. The free version is enough.
2. Drag `raatpack-matlab-check.zip` from your computer into the file list on the left. Wait for the upload to finish.
3. Copy this line, paste it after the `>>` in the **Command Window**, and press Enter:

   ```matlab
   unzip('raatpack-matlab-check.zip'); cd('raatpack-matlab-check'); run_checks
   ```

4. Leave the tab open while it counts through the checks. It is done when it says **Finished**. Some checks stop early on purpose, and it tells you how many.
5. In the file list on the left, right-click `matlab_results.txt`, choose **Download**, and send that file back.

If it stops with red text, send a screenshot of the text, and `matlab_results.txt` if it is there.

## What is in it

| Folder | Contents |
|---|---|
| `original` | Version 2's own files, unchanged |
| `lifted` | Dynamic Modulus. Version 2 has no calculation file for it, so these lines were copied, unchanged, from its screen code, `DynamicModulus.m` |
| `stand_ins` | Answers version 2's pop-up questions, since nobody is there to click |
| `data`, `templates` | The sample files and their settings. The settings are stored as text, which is how version 2 read them. The four `.dat` files are made up from the samples |
| `inputs` | The same curves as version 4 read them, so the calculations are checked even if a newer MATLAB opens a file differently |

| Lines of `DynamicModulus.m` | What they do |
|---|---|
| 793–814 | Volumetrics and maximum modulus |
| 1270–1301 | Binder from DSR tests |
| 1337–1411 | Binder from its grade |
| 1436–1465 | Binder from penetration tests |
| 1483–1511 | Binder from rotational viscosity |
| 4554–5231 | Opening the files and averaging the replicates |
| 5449–6370 | All six master curve methods and their phase-angle fits |
| 6804–6828 | Hirsch modulus |

To build the zip again, run this in `RAATPackv4/backend`: `.venv/bin/python ../matlab-check/make_inputs.py`
