function save_screen(~, handles)
% Stands in for guidata() in the lifted Dynamic Modulus steps: keeps what version 2 stores.
global SAVED_SCREEN
SAVED_SCREEN = handles;
end
