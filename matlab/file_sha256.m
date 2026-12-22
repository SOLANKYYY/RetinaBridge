function digest=file_sha256(path)
% Stream file bytes to avoid holding a full dataset or model in memory.
fid=fopen(path,'rb');
assert(fid>=0,'Cannot read %s',path);
cleanup=onCleanup(@()fclose(fid));
md=java.security.MessageDigest.getInstance('SHA-256');
while ~feof(fid)
    chunk=fread(fid,1048576,'*uint8');
    if ~isempty(chunk), md.update(typecast(chunk,'int8')); end
end
digest=lower(reshape(dec2hex(typecast(md.digest(),'uint8'),2).',1,[]));
end
