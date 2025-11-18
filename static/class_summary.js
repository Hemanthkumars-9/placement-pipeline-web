// simple JS to fetch class summary and render basic info
async function showSummary(classId) {
  const res = await fetch(`/api/class_summary/${classId}`);
  const data = await res.json();
  console.log(data);
  alert(`Class ${data.class_id}: ${data.placed_count} placed, ${data.intern_count} internships, avg LPA ${data.average_lpa_of_placed}`);
}
