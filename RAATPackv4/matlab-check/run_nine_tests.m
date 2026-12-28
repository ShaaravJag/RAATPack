function run_nine_tests(here)
% The nine tests that have their own calculation file in version 2.
%
% Each check runs up to twice. "file": version 2 opens the sample file and calculates from it.
% "curve": version 2 calculates from the curve version 4 read. If only "file" is different, the
% difference is in opening the file. If both are, it is in the calculation.
inputs = load(fullfile(here, 'inputs', 'nine_tests.mat'));
cases = inputs.cases;
for i = 1:numel(cases)
    c = cases{i};
    fprintf('%3d of %d  %s\n', i, numel(cases), c.id);
    if ~isempty(c.file)
        answer_with(c);
        opened = attempt(c.id, 'file opened', @() open_file(c, here));
        if ~isempty(fieldnames(opened)) && ~c.open_only
            attempt(c.id, 'file', @() calculate(c, opened));
        end
    end
    if ~c.open_only
        answer_with(c);
        attempt(c.id, 'curve', @() calculate(c, c.curve));
    end
end
end


function answer_with(c)
% What to answer when version 2 asks about a slope or a trim.
global SCRIPTED
SCRIPTED = struct('trim', c.trim, 'slope', c.slope, 'left', c.left_slopes, 'right', c.right_slopes, 'points', c.first_pick);
end


function d = open_file(c, here)
% Opens a machine file with version 2's own opener for that test.
file = string(fullfile(here, 'data', c.file));
template = fullfile(here, 'templates', c.template);
if ~isempty(c.template)
    settings = table2cell(readtable(template, 'ReadVariableNames', false));
    save_value(c.id, 'file opened', 'template', sprintf('%s|', string(settings(:, 2))));
end
switch c.test
    case {'ideal_ct', 'htidt', 'bond'}
        [x, y] = file_opener(template, file, 1);
        d = struct('x', x{1}, 'y', y{1});
    case 'scb'
        [x, y] = SCBopen({c.id}, template, file, 1);
        d = struct('x', x{1}, 'y', y{1});
    case 'cold_scb'
        [time, stroke, kN, cod] = ColdSCBopen(template, file, 1);
        d = struct('time', time{1}, 'stroke', stroke{1}, 'load', kN{1}, 'cod', cod{1});
    case 'dct'
        [time, stroke, kN, cod] = DCTopen(template, file, 1);
        d = struct('time', time{1}, 'stroke', stroke{1}, 'load', kN{1}, 'cod', cod{1});
    case 'apa'
        [left, center, right, cycles_left, cycles_center, cycles_right, cycles_avg, avg] = APAopen(file, 1);
        d = struct('left', left{1}, 'center', center{1}, 'right', right{1}, 'cycles_left', cycles_left{1}, ...
            'cycles_center', cycles_center{1}, 'cycles_right', cycles_right{1}, 'cycles_avg', cycles_avg{1}, 'avg', avg{1});
    case 'hamburg'
        [left, right, cycles_left, cycles_right] = HAMopen(file, 1);
        d = struct('left', left{1}, 'right', right{1}, 'cycles_left', cycles_left{1}, 'cycles_right', cycles_right{1});
    case 'beam'
        [cycles, stiffness, modulus, normalized] = beam_opener(template, file, 1);
        d = struct('cycles', cycles{1}, 'stiffness', stiffness{1}, 'modulus', modulus{1}, 'normalized_modulus', normalized{1});
end
end


function r = calculate(c, d)
% Runs version 2's own calculation, with the inputs in the order its screen passes them.
r = struct();
switch c.test
    case 'ideal_ct'
        [r.peak, r.L, r.Str, r.Gf, r.Slope, r.Gf_S, r.Gf_SL_D2, r.CTIndex] = ...
            CTIndexfinder(d.x, d.y, c.thickness_mm, c.diameter_mm);
    case 'htidt'
        [r.peak_N, r.IDT_strength] = IDTStrfinder(d.x, d.y, c.thickness_mm, c.diameter_mm);
    case 'bond'
        [r.peak, r.displacementatpeak, r.Bond_strength, r.length_in, r.diameter_in] = ...
            BondStrfinder(d.x, d.y, c.diameter_mm, c.length_mm);
    case 'scb'
        [r.peak, r.Str, r.Gf, r.Slope, r.FI, r.InfPtx, r.InfPty, r.x1line, r.y1line, r.fittedvals] = ...
            FIfinder(d.x, d.y, c.thickness_mm, c.ligament_mm, c.id);
    case 'cold_scb'
        [r.export_Gf, ~, ~, ~, ~, r.peak, r.time_at_peak, r.slope_pre_peak, r.b_pre_peak, ~, ~, r.Uc, r.stiffness, ...
            r.K, r.W, r.W_tail, r.W_total, r.Gf, r.Gf_without_tail, r.slope, r.b, r.Tail_x, r.Tail_y, r.tail_success] = ...
            ColdSCBfinder(d.time, d.stroke, d.load, d.cod, c.thickness_mm, c.radius_mm, c.notch_mm);
    case 'dct'
        [r.peakload, r.displacementatpeak, r.timeatpeak, r.testduration, r.Gf, r.fittedCOD, r.slope, r.b] = ...
            DCTfinder(d.time, d.stroke, d.load, d.cod, c.thickness_mm, c.ligament_mm);
    case 'apa'
        [r.left_rutting, r.center_rutting, r.right_rutting, r.average_rutting] = ...
            APAfinder(d.left, d.center, d.right, d.avg);
    case 'hamburg'
        [~, ~, ~, ~, r.InfPtx1_R, r.InfPty1_R, ~, ~, ~, ~, r.InfPtx1_L, r.InfPty1_L, ...
            r.Max_Rut_left, r.Stripping_Slope_left, r.Creeping_Slope_left, r.SIP_Ratio_left, r.Inf_Pt_left, ...
            r.Max_Rut_right, r.Stripping_Slope_right, r.Creeping_Slope_right, r.SIP_Ratio_right, r.Inf_Pt_right, ...
            r.Avg_Rut1, r.Avg_CS1, r.Avg_SS1, r.Avg_InfPt1, r.Avg_SIP_Ratio] = ...
            HAMfinder(d.cycles_left, d.cycles_right, d.left, d.right, c.id);
    case 'beam'
        [~, ~, r.x1, r.x2, r.x3, r.x4, r.x5, r.x6, r.rsq_ASTM, r.rsq_AASHTO, r.stiffness_N50, r.E_N50, r.A, r.b, ...
            r.nf50_AASHTO, r.nf50_ASTM, r.max_normalized_modulus, r.x_at_max] = ...
            Beamfinder(d.cycles, d.stiffness, d.modulus, d.normalized_modulus);
end
end
