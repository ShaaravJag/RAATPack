function [x, y] = getpts(varargin)
% Stands in for clicking on the chart. Gives the next point the check has ready.
global SCRIPTED
if isempty(SCRIPTED.points)
    error('Version 2 asked the operator to pick a point here.');
end
x = SCRIPTED.points(1);
y = 0;
SCRIPTED.points(1) = [];
end
