new QWebChannel(qt.webChannelTransport,channel=>{
  const bridge=channel.objects.bridge, api={};
  for(const name of ['bootstrap','read','thumbnail','choose','save','backups']){
    api[name]=async(...args)=>{
      const result=JSON.parse(await bridge.request(name,JSON.stringify(args)));
      if(!result.ok)throw new Error(result.message);
      return result.value;
    };
  }
  window.pywebview={api};
  window.dispatchEvent(new Event('pywebviewready'));
});
