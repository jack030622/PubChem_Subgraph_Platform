// Check rendering and filters of the self-contained viewer with a minimal DOM.
const fs=require('fs'),vm=require('vm'),assert=require('assert')
const source=fs.readFileSync(process.argv[2],'utf8').split('<script>')[1].split('</script>')[0]
const dom={};for(const id of ['protein','assay','k','seed','unit','note','scores','details'])dom[id]={value:''}
dom.protein.value='CHEMBL340';dom.k.value='0'
const ctx={document:{getElementById:id=>dom[id]}}
vm.runInNewContext(source,ctx,{timeout:3000})
for(const p of ['CHEMBL340','CHEMBL203']){
 dom.protein.value=p;dom.assay.value='';dom.protein.onchange()
 const opts=[...dom.assay.innerHTML.matchAll(/<option>(CHEMBL\d+)<\/option>/g)].map(x=>x[1]);assert.equal(opts.length,3)
 for(const a of ['',...opts])for(const k of ['0','32'])for(const s of (a?['','17','43','89']:[''])){
  dom.assay.value=a;dom.k.value=k;dom.seed.value=s;dom.assay.onchange()
  const r=dom.scores.innerHTML;assert(!/NaN|undefined/.test(r));assert(r.includes('AssayMatch-local'))
  assert.equal(r.match(/<tr/g).length,k==='0'?12:13)
  assert.equal(dom.details.innerHTML.match(/<tr/g).length,a?(s?2:4):10)
 }
}
console.log('PASS 52 viewer states')
