function answer = questdlg(question, varargin)
% Stands in for version 2's pop-up questions. Accepts the automatic result unless the check has
% points to pick, in which case getpts gives them.
global SCRIPTED
answer = 'Yes';
switch question
    case 'Trim Beginning?'
        key = 'trim';
    case 'Is this Slope ok?'
        key = 'slope';
    case 'Are the left wheel slopes okay?'
        key = 'left';
    case 'Are the right wheel slopes okay?'
        key = 'right';
    otherwise
        return
end
points = SCRIPTED.(key);
SCRIPTED.(key) = [];
if strcmp(key, 'trim')
    if isempty(points), answer = 'No'; end
elseif ~isempty(points)
    answer = 'No';                              % "No" is how version 2 lets the operator pick
end
if ~isempty(points)
    SCRIPTED.points = points;
end
end
