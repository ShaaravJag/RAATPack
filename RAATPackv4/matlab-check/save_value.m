function save_value(id, part, name, value)
% Adds one line to the results: which check, which part, the name, its kind, its size, its values.
% Numbers have 17 significant digits, which is enough to get the exact number back.
global RESULTS_FILE
if ischar(value) || isstring(value)
    kind = 'text';
    shown = regexprep(char(value), '\s+', ' ');
elseif ~(isnumeric(value) || islogical(value))
    return                                      % anything else is version 2's own bookkeeping
elseif ~isreal(value)
    kind = 'complex';
    shown = sprintf('%.17g ', [real(value(:)); imag(value(:))]);
elseif numel(value) > 400
    kind = 'long';                              % a curve: first, last, smallest, largest, total
    v = double(value(:));
    shown = sprintf('%.17g ', [v(1), v(end), min(v), max(v), sum(v)]);
else
    kind = 'number';
    shown = sprintf('%.17g ', double(value(:)));
end
fprintf(RESULTS_FILE, '%s\t%s\t%s\t%s\t%d\t%d\t%s\n', id, part, name, kind, size(value, 1), size(value, 2), strtrim(shown));
end
