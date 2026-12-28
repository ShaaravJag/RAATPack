function v = screen_value(item, name)
% Stands in for get() in the lifted Dynamic Modulus steps: reads a box on version 2's screen.
if nargin < 2
    v = item;
else
    v = item.(name);
end
end
