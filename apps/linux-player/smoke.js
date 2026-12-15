(async()=>{
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  try{
    $('demo').click();
    for(let i=0;i<80&&engine.loading;i++)await sleep(100);
    await sleep(600);
    if(!engine.playing||engine.clock()<=0)throw Error('start '+$('notice').textContent);
    console.error('Renderer '+(gl?'WebGL 2':'Orbit'));
    if(shaderError&&!shaderError.includes('unavailable'))throw Error(shaderError);
    $('studio').click();
    const picker=$('controls').querySelector('select');
    if(!picker||picker.options.length!==6)throw Error('Studio');
    $('close').click();
    engine.seek(9.4);
    for(const scene of scenes){picker.value=scene;picker.oninput();await sleep(340);if(gl&&gl.getError())throw Error(scene)}
    if(engine.clock()<10||!bands.some(x=>x>0))throw Error('audio '+engine.clock()+' '+bands);
    $('lyrics').click();await sleep(400);
    if(lines.length!==8||active<2)throw Error('lyrics');
    $('words').children[5].click();await sleep(300);
    if(engine.clock()<20)throw Error('seek');
    $('play').click();
    $('themes').click();
    $('controls').querySelectorAll('button')[1].click();
    if(state.colors[0]!=='#C6ADFF')throw Error('Palette');
    $('heart').click();$('queue').click();
    if(state.liked[0].id!=='demo'||rows.length!==1)throw Error('Library');
    menu(demo,0);$('menuBody').querySelector('button').click();
    if(state.queue.length!==2)throw Error('Queue');
    console.log('HALO_TEST PASS');
  }catch(e){console.log('HALO_TEST '+e.message)}
})();
