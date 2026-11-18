The data format is csv and the data is composed of like this
time[0], left index pos(3)[1~3], left index ori(4)[4~7], left index force[8], 
right index pos(3)[9-11], right index ori(4)[12-15], right index force[16]

The coordinate is shown in the attached figure, the up direction is y-direction
and the navel position in this coordinate is (174.5, 56.4, -16.4) mm

The unit of each data are as follows:
time: second
pos: mm
ori: quaternion
force: N

the raw folder contains raw data
and the high force filtered folder contains filtered data which removed impulsive force responses (5N>)