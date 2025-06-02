import { getCookie } from "./utils.js";

let countDownDate;

var x = setInterval(function() {

  var now = new Date().getTime();
    
  // Find the distance between now and the count down date
  var distance = countDownDate - now;
    
  // Time calculations for days, hours, minutes and seconds
  var hours = Math.floor((distance % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
  var minutes = Math.floor((distance % (1000 * 60 * 60)) / (1000 * 60));
  var seconds = Math.floor((distance % (1000 * 60)) / 1000);
    
  document.getElementById("counter").innerHTML = hours + "h "
  + minutes + "m " + seconds + "s ";
    
  // If the count down is over, write some text 
  console.log(countDownDate);
  if (distance < 0) {
    document.getElementById("counter").innerHTML = "You can turn the wheel !";
  }
}, 1000);

// INIT
export function init_time_to_spin()  {
      (async () => {
          try {
            const response = await fetch(`/time_to_spin/`, {
              method: 'GET',
              headers: {
                  'Content-Type': 'application/json',
                  'X-CSRFToken': getCookie('csrftoken')
              },
            });
            if (!response.ok) {
              console.error(`Can't retrieve time_to_spin: ${response.status}`);
              return;
            }
            
            const result = await response.json()
            console.log(result)

            // Convert the API response to a future timestamp
            const timeParts = result.timeToSpin.split(":");
            const hours = parseInt(timeParts[0], 10);
            const minutes = parseInt(timeParts[1], 10);
            const seconds = parseFloat(timeParts[2]);

            const now = new Date().getTime();
            const futureTime = now + (hours * 60 * 60 * 1000) + (minutes * 60 * 1000) + (seconds * 1000);

            countDownDate = futureTime;

          } catch (error) {
              console.error('Error during time_to_spin update:', error);
          }
      })();
}

init_time_to_spin();
