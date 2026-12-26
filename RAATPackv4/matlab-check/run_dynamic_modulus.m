function run_dynamic_modulus(here)
% Dynamic Modulus. Version 2 has no calculation file for this test: the steps are inside its screen
% code. make_inputs.py copies those lines, unchanged, into the functions in the "lifted" folder.
%
% Each set of master curves runs twice. "file": from the table MATLAB averaged itself.
% "curve": from the table version 4 averaged.
inputs = load(fullfile(here, 'inputs', 'dynamic_modulus.mat'));
cases = inputs.cases;
file_type = readable_files(fullfile(here, 'data'), cases{1}.files{1});
save_value('about', 'matlab', 'dynamic modulus files', file_type);

for k = 1:numel(inputs.grades)
    screen = blank_screen();
    attempt(['dynamic_modulus | binder table | ' inputs.grades{k}], 'curve', ...
        @() step(@dm_binder_grade, screen, struct('Value', k + 2), {}));    % after the heading and "None"
end
attempt('dynamic_modulus | one replicate | standard deviation', 'curve', ...
    @() struct('nanstd', nanstd([5 NaN NaN], [], 2)));

for i = 1:numel(cases)
    c = cases{i};
    fprintf('%3d of %d  %s\n', i, numel(cases), c.id);
    c.files = strrep(c.files, '.csv', file_type);
    run_case(c, here);
end
end


function file_type = readable_files(folder, name)
% Version 2 opens these files with xlsread, which cannot read .csv files in every MATLAB. The
% package has each one as .xlsx too, with the same cells.
file_type = '.xlsx';
try
    [~, ~, cells] = xlsread(fullfile(folder, name));
    if any(strcmpi(' Dynamic modulus (MPa)', cells(:, 1)))
        file_type = '.csv';
    end
catch
end
end


function run_case(c, here)
screen = blank_screen();
screen.PathName = fullfile(here, 'data');
screen.edit20.String = c.ref_temp_c;
screen.uitable1.Data = num2cell(c.volumetrics);
screen.uitable63.Data = num2cell(c.gradation);
screen.uibuttongroup10.SelectedObject = struct('Tag', c.temperature_button);
screen.uibuttongroup7.SelectedObject = struct('Tag', c.frequency_button);

done = attempt(c.id, 'volumetrics', @() step(@dm_volumetrics, screen, [], {'EMAX', 'VMA', 'VFA'}));
if ~isfield(done, 'screen'), return, end
screen = done.screen;
screen.uitable28.Data = screen.EMAX;

hObject = [];
switch c.binder
    case 'dsr'
        lifted = @dm_binder_dsr;
        screen.uitable33.Data = num2cell(c.binder_rows);
    case 'penetration'
        lifted = @dm_binder_penetration;
        screen.uitable35.Data = num2cell(c.binder_rows);
    case 'rotational'
        lifted = @dm_binder_rotational;
        screen.uitable36.Data = num2cell(c.binder_rows);
    case 'pg'
        lifted = @dm_binder_grade;
        hObject = struct('Value', c.binder_rows);
end
done = attempt(c.id, 'binder', @() step(lifted, screen, hObject, {'A', 'VTS'}));
if ~isfield(done, 'screen'), return, end
screen = done.screen;

% from the files
opened = screen;
menus = {'popupmenu3', 'popupmenu4', 'popupmenu5', 'popupmenu6', 'popupmenu7', 'popupmenu8', ...
    'popupmenu9', 'popupmenu10', 'popupmenu11'};
boxes = {'edit17', 'edit18', 'edit19', 'edit51', 'edit50', 'edit49', 'edit54', 'edit53', 'edit52'};
for k = 1:9
    opened.(menus{k}).Value = 1;
    opened.(menus{k}).String = c.files(k);
    opened.(boxes{k}).String = c.temperatures{k};
end
averaged = attempt(c.id, 'average', @() step(@dm_average, opened, [], {'tabledata_average', ...
    'blackspacedata_average', 'fulltabledata_average', 'stdev_E', 'tabledata_sample1', 'tabledata_sample2', 'tabledata_sample3'}));
predicted = attempt(c.id, 'hirsch', @() step(@dm_hirsch, screen, [], ...
    {'temps_F_Hirsch', 'frequency_Hirsch', 'E_Hirsch', 'logE_measured_Hirsch_EA'}));
if isfield(averaged, 'screen') && isfield(predicted, 'screen')
    opened = averaged.screen;
    for name = {'temps_F_Hirsch', 'frequency_Hirsch', 'E_Hirsch', 'logE_measured_Hirsch_EA'}
        opened.(name{1}) = predicted.screen.(name{1});
    end
    all_curves(c, 'file', opened);
end

% from version 4's table
screen.tabledata_average = c.table;
screen.ogdata = c.table;
screen.blackspacedata_average = c.table(:, [1 6 5]);
screen.stdev_E = c.stdev_E;
screen.temps_F_Hirsch = c.hirsch(:, 1);
screen.frequency_Hirsch = c.hirsch(:, 2);
screen.E_Hirsch = c.hirsch(:, 3);
screen.logE_measured_Hirsch_EA = log10(c.hirsch(:, 3));
all_curves(c, 'curve', screen);
end


function all_curves(c, part, screen)
% One method at a time, so one that stops does not take the others with it. The Hirsch VTS method
% uses values that the Hirsch EA method leaves behind, so what each leaves is passed to the next.
methods = {'checkbox85', 'checkbox94', 'checkbox96', 'checkbox86', 'checkbox87', 'checkbox95'};
names = {'EA', 'VTS', 'NoConstr', 'Witczak', 'Hirsch_EA', 'Hirsch_VTS'};
for k = 1:numel(methods)
    for j = 1:numel(methods)
        screen.(methods{j}).Value = double(j == k);
    end
    keep = strcat({'bestx2_', 'error_', 'reduced_', 'reducedfrequency_', 'logE_measured_', ...
        'logE_predicted_', 'x_', 'y_', 'E_'}, names{k});
    done = attempt([c.id ' | ' names{k}], part, @() step(@dm_master_curves, screen, [], keep));
    if isfield(done, 'screen')
        screen = done.screen;
    end
end
end


function out = step(lifted, screen, hObject, keep)
% Runs one lifted step and returns the numbers to save. "screen" is what version 2 calls handles.
global SAVED_SCREEN
SAVED_SCREEN = [];
out = struct();
try
    [screen, out] = lifted(screen, hObject);
catch problem
    if isempty(SAVED_SCREEN)
        rethrow(problem);
    end
    screen = SAVED_SCREEN;                      % version 2 had already stored its numbers
    out.stopped_after_saving = problem.message;
end
for k = 1:numel(keep)
    if isfield(screen, keep{k})
        out.(keep{k}) = screen.(keep{k});
    end
end
out.screen = screen;
end
