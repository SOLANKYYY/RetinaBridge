function files=resolve_images(dataRoot,ids)
folder=fullfile(dataRoot,'train_images');
entries=dir(folder); names=string({entries(~[entries.isdir]).name})';
names=names(endsWith(lower(names),[".jpg",".jpeg",".png"]));
keys=regexprep(names,'\.[^.]+$','');
assert(numel(unique(keys))==numel(keys),'Ambiguous image extensions in train_images.');
[found,idx]=ismember(string(ids),keys);
assert(all(found),'Missing images at the supplied dataset root.');
files=cellstr(fullfile(folder,names(idx)));
end
