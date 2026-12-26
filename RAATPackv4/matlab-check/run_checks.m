function run_checks
% Runs version 2's original calculations on the sample files and saves what they give.
%
% Type run_checks in the Command Window. The answers go into matlab_results.txt, in this folder.
% If one calculation stops, the reason is saved and the rest still run.
here = fileparts(mfilename('fullpath'));

% The stand-ins answer version 2's pop-up questions, so they have to be found first.
old_path = addpath(fullfile(here, 'stand_ins'), fullfile(here, 'original'), fullfile(here, 'lifted'));
old_warnings = warning('off', 'all');
canvas = figure('Visible', 'off');
old_visible = get(0, 'DefaultFigureVisible');
set(0, 'DefaultFigureVisible', 'off');
tidy = onCleanup(@() put_back(old_path, old_warnings, old_visible, canvas));

global RESULTS_FILE STOPPED SCRIPTED
STOPPED = 0;
SCRIPTED = struct('trim', [], 'slope', [], 'left', [], 'right', [], 'points', []);
RESULTS_FILE = fopen(fullfile(here, 'matlab_results.txt'), 'w', 'n', 'UTF-8');
save_value('about', 'matlab', 'version', version);
save_value('about', 'matlab', 'package', strtrim(fileread(fullfile(here, 'inputs', 'package.txt'))));
needed = {'fitlm', 'knnsearch', 'nanstd', 'fit', 'fmincon'};
for k = 1:numel(needed)
    found = exist(needed{k}, 'file') > 0;
    save_value('about', 'matlab', ['has ' needed{k}], double(found));
    if ~found
        fprintf('This MATLAB does not have %s. The calculations that use it will be skipped.\n', needed{k});
    end
end

run_nine_tests(here);
run_dynamic_modulus(here);

save_value('about', 'matlab', 'stopped', STOPPED);
save_value('about', 'matlab', 'complete', 1);
fclose(RESULTS_FILE);
fprintf('\nFinished. %d calculations stopped early, which is expected for some.\n', STOPPED);
fprintf('Please download matlab_results.txt from this folder and send it back.\n');
end


function put_back(old_path, old_warnings, old_visible, canvas)
path(old_path);
warning(old_warnings);
set(0, 'DefaultFigureVisible', old_visible);
if ishandle(canvas)
    delete(canvas);
end
end
