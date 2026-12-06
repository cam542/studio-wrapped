// Stored ZIP entries keep the archive portable without remote scripts or dependencies.
function zipFiles(files) {
  const enc=new TextEncoder(), parts=[], directory=[];
  let offset=0;
  function header(n,fields){const b=new Uint8Array(n),v=new DataView(b.buffer);for(const [at,size,num] of fields)v[size===2?'setUint16':'setUint32'](at,num,true);return b}
  for(const [name,value] of Object.entries(files)){
    const data=enc.encode(value),fn=enc.encode(name);let crc=-1;
    for(const byte of data){crc^=byte;for(let i=0;i<8;i++)crc=(crc>>>1)^((crc&1)?0xedb88320:0)}
    const common=[[4,2,20],[14,4,~crc],[18,4,data.length],[22,4,data.length],[26,2,fn.length]];
    const local=header(30,[[0,4,0x04034b50],...common]);parts.push(local,fn,data);
    directory.push(header(46,[[0,4,0x02014b50],[4,2,20],[6,2,20],[16,4,~crc],[20,4,data.length],[24,4,data.length],[28,2,fn.length],[42,4,offset]]),fn);
    offset+=30+fn.length+data.length;
  }
  const count=Object.keys(files).length,len=directory.reduce((n,b)=>n+b.length,0);
  return new Blob([...parts,...directory,header(22,[[0,4,0x06054b50],[8,2,count],[10,2,count],[12,4,len],[16,4,offset]])],{type:'application/zip'});
}
