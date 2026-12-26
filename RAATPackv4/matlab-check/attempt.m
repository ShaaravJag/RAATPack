function out = attempt(id, part, job)
% Runs one calculation and saves every number it gives. If it stops, saves the reason instead.
global STOPPED
out = struct();
try
    printed = evalc('out = job();');  %#ok<NASGU> version 2 prints as it goes
    names = fieldnames(out);
    for k = 1:numel(names)
        save_value(id, part, names{k}, out.(names{k}));
    end
    save_value(id, part, 'finished', 1);
catch problem
    STOPPED = STOPPED + 1;
    out = struct();
    save_value(id, part, 'stopped', problem.message);
end
end
