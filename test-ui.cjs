const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict')
const nodes={}
const querySelector=s=>nodes[s]??={innerHTML:'',clientWidth:390,clientHeight:300,value:'0'}
const html=fs.readFileSync('app/src/main/assets/index.html','utf8')
const context={window:{},document:{querySelector,addEventListener(){}},confirm:()=>true,scrollTo(){},setInterval(){},setTimeout(){},clearTimeout(){},assert}
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0]+
`;(async()=>{
assert.match(main.innerHTML,/Explore/)
preview()
for(const item of ["67","65","Katy Freeway","Houston, Texas","Eastbound","2 mph over","3s ago","78% battery"])assert.ok(main.innerHTML.includes(item),item)
locate(0);assert.ok(main.innerHTML.includes("No reliable mapped limit"));locate(2)
assert.ok(!drivingCard({name:"Test",fix:{...person("c").fix,t:now()-30}}).includes("Possible speeding"))
assert.equal($('#map').innerHTML.match(/class="marker"/g).length,3)
toggle();assert.ok(sharing)
await act('pause');assert.equal(me().fix,null)
toggle();await act('check');await act('sos')
go(1);await act('place',{name:'Test',lat:2,lon:4,radius:100})
assert.match(main.innerHTML,/Test/)
go(2);await trail();assert.match($('section').innerHTML,/12 samples/)
go(3);await act('chat',{msg:'<script>'});assert.match(main.innerHTML,/&#60;script&#62;/)
go(4);await invite();assert.match($('#invite').innerHTML,/DEMO-ONLY/)
assert.match(main.innerHTML,/Join requests/);$('#pin0').value='123456';await review(0,true);assert.equal(state.people.length,4);assert.equal(state.requests.length,0)
waiting({pairing:'012345',seconds:123});assert.match(main.innerHTML,/012345/);assert.equal($('nav').innerHTML,'')

await act('leave');assert.equal(state,null)
})()`,context).then(()=>console.log('UI logic passed'))
